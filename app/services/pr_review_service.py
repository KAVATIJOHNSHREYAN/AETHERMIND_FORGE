import json
from pathlib import Path
import subprocess
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.phase16_18 import PRReviewReport
from app.models.workspace import Workspace


class PRReviewService:
    """AI Pull Request & Branch Diff Review service."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def review_diff(
        self, workspace: Workspace, base_ref: str = "HEAD~1", head_ref: str = "HEAD"
    ) -> PRReviewReport:
        ws_dir = Path(workspace.local_path)
        diff_text = ""
        changed_files: list[str] = []

        if ws_dir.exists():
            res = subprocess.run(
                ["git", "diff", "--name-only", base_ref, head_ref],
                cwd=str(ws_dir),
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode == 0:
                changed_files = [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]
            diff_res = subprocess.run(
                ["git", "diff", base_ref, head_ref],
                cwd=str(ws_dir),
                capture_output=True,
                text=True,
                check=False,
            )
            if diff_res.returncode == 0:
                diff_text = diff_res.stdout[:15000]

        findings: list[dict] = []
        if "eval(" in diff_text or "exec(" in diff_text:
            findings.append({"severity": "High", "message": "Dynamic code execution (eval/exec) introduced in diff."})
        if "verify=False" in diff_text:
            findings.append({"severity": "Medium", "message": "TLS verification disabled in diff."})
        if not changed_files:
            findings.append({"severity": "Info", "message": "No changed files detected between refs."})

        penalty = sum(15 if f["severity"] == "High" else 5 if f["severity"] == "Medium" else 0 for f in findings)
        score = round(max(0.0, 100.0 - penalty), 1)
        summary = (
            f"Reviewed {len(changed_files)} changed file(s) between `{base_ref}` and `{head_ref}`.\n"
            f"Merge Readiness Score: **{score}/100**."
        )

        report = PRReviewReport(
            workspace_id=workspace.id,
            base_ref=base_ref,
            head_ref=head_ref,
            merge_readiness_score=score,
            files_changed=len(changed_files),
            findings_json=json.dumps(findings),
            summary_markdown=summary,
        )
        self.db.add(report)
        self.db.commit()
        self.db.refresh(report)
        return report

    def list_reviews(self, workspace_id: int) -> list[PRReviewReport]:
        stmt = (
            select(PRReviewReport)
            .where(PRReviewReport.workspace_id == workspace_id)
            .order_by(PRReviewReport.created_at.desc())
        )
        return list(self.db.scalars(stmt).all())

    def fetch_open_github_prs(self, repo_full_name: str, token: str | None = None) -> list[dict]:
        """Fetch open Pull Requests from GitHub API for live PR review."""
        import httpx

        headers = {"Accept": "application/vnd.github+json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.get(
                    f"https://api.github.com/repos/{repo_full_name}/pulls",
                    params={"state": "open", "per_page": 10},
                    headers=headers,
                )
            if resp.status_code != 200:
                return []
            return [
                {
                    "number": pr["number"],
                    "title": pr["title"],
                    "author": pr["user"]["login"],
                    "head": pr["head"]["ref"],
                    "base": pr["base"]["ref"],
                    "html_url": pr["html_url"],
                }
                for pr in resp.json()
            ]
        except Exception:
            return []
