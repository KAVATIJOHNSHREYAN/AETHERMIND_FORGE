from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import stat
import subprocess
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decrypt_token
from app.models.repository import Repository
from app.models.user import User
from app.models.workspace import Workspace
from app.repositories.workspace_repository import WorkspaceRepository


class WorkspaceError(Exception):
    """Raised when workspace cloning, branch switching, or cleanup fails."""


def _force_remove_tree(path: Path) -> None:
    """Remove a directory tree, clearing read-only bits (e.g. .git pack files on Windows)."""
    if not path.exists():
        return

    def _on_exc(func, p, _exc):
        os.chmod(p, stat.S_IWRITE)
        func(p)

    shutil.rmtree(path, onexc=_on_exc)


def _compute_dir_size(path: Path) -> int:
    """Return total size in bytes of files inside path."""
    if not path.exists():
        return 0
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def _run_git(args: list[str], cwd: Path | None = None, timeout: int = 120) -> str:
    """Execute a git command and return stdout, raising WorkspaceError on failure."""
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise WorkspaceError("Git operation timed out (repository may be too large).") from exc
    except FileNotFoundError as exc:
        raise WorkspaceError("Git is not installed on the server.") from exc

    if result.returncode != 0:
        err = (result.stderr or result.stdout or "Unknown git error").strip()
        # Redact any embedded token if present
        if "x-access-token:" in err:
            err = "Git authentication or repository access failed."
        raise WorkspaceError(err)

    return result.stdout.strip()


class WorkspaceService:
    """Manages isolated repository clones, branch switching, and cleanup."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.store = WorkspaceRepository(db)

    def _workspace_dir(self, user_id: int, repository_id: int) -> Path:
        settings = get_settings()
        root = Path(settings.WORKSPACE_ROOT).resolve()
        return root / f"user_{user_id}" / f"repo_{repository_id}"

    def _build_clone_url(self, user: User, repo: Repository) -> str:
        base_url = repo.html_url or f"https://github.com/{repo.full_name}"
        if base_url.startswith("https://") and not base_url.endswith(".git"):
            base_url = f"{base_url}.git"
        if repo.is_private and user.github_token_encrypted:
            token = decrypt_token(user.github_token_encrypted)
            if token and base_url.startswith("https://"):
                return base_url.replace("https://", f"https://x-access-token:{token}@", 1)
        return base_url

    def _refresh_git_metadata(self, workspace: Workspace, target_dir: Path) -> None:
        commit_hash = _run_git(["rev-parse", "--short", "HEAD"], cwd=target_dir)
        commit_msg = _run_git(["log", "-1", "--pretty=%s"], cwd=target_dir)
        workspace.latest_commit_hash = commit_hash[:64]
        workspace.latest_commit_message = commit_msg[:500]
        workspace.size_bytes = _compute_dir_size(target_dir)
        workspace.status = "ready"
        workspace.error_message = None
        workspace.last_synced_at = datetime.now(timezone.utc)

    def clone_or_sync(self, user: User, repo: Repository, branch: str | None = None) -> Workspace:
        target_branch = (branch or repo.default_branch or "main").strip()
        target_dir = self._workspace_dir(user.id, repo.id)
        existing = self.store.get_by_user_and_repo(user.id, repo.id)

        if existing and existing.status == "ready" and target_dir.exists():
            # Already cloned: switch/pull instead of duplicating
            return self.switch_branch(existing, target_branch)

        workspace = existing or Workspace(
            user_id=user.id,
            repository_id=repo.id,
            local_path=str(target_dir),
            active_branch=target_branch,
            status="cloning",
        )
        workspace.active_branch = target_branch
        workspace.status = "cloning"
        workspace.error_message = None
        workspace = self.store.save(workspace)

        if target_dir.exists():
            _force_remove_tree(target_dir)
        target_dir.parent.mkdir(parents=True, exist_ok=True)

        clone_url = self._build_clone_url(user, repo)
        try:
            _run_git(
                ["clone", "--depth", "1", "--branch", target_branch, clone_url, str(target_dir)],
                timeout=180,
            )
            self._refresh_git_metadata(workspace, target_dir)
        except WorkspaceError as exc:
            # Clean up partial clone directory on failure
            _force_remove_tree(target_dir)
            workspace.status = "error"
            workspace.error_message = str(exc)
            self.store.save(workspace)
            raise

        return self.store.save(workspace)

    def switch_branch(self, workspace: Workspace, branch: str) -> Workspace:
        target_branch = branch.strip()
        if not target_branch:
            raise WorkspaceError("Branch name cannot be empty.")

        target_dir = Path(workspace.local_path)
        if not target_dir.exists():
            raise WorkspaceError("Workspace directory is missing. Please re-clone.")

        try:
            _run_git(["fetch", "--depth", "1", "origin", target_branch], cwd=target_dir)
            _run_git(["checkout", "-B", target_branch, "FETCH_HEAD"], cwd=target_dir)
            workspace.active_branch = target_branch
            self._refresh_git_metadata(workspace, target_dir)
        except WorkspaceError as exc:
            workspace.status = "error"
            workspace.error_message = str(exc)
            self.store.save(workspace)
            raise

        return self.store.save(workspace)

    def delete_workspace(self, workspace: Workspace) -> None:
        _force_remove_tree(Path(workspace.local_path))
        self.store.delete(workspace)
