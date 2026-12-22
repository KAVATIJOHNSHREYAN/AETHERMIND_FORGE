from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from sqlalchemy.orm import Session

from app.models.indexed_file import IndexedFile
from app.models.workspace import Workspace
from app.repositories.file_index_repository import FileIndexRepository

EXCLUDED_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    "env",
    "dist",
    "build",
    ".pytest_cache",
    ".mypy_cache",
    ".next",
    "target",
    "bin",
    "obj",
}

BINARY_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".ico", ".webp", ".svg",
    ".woff", ".woff2", ".ttf", ".eot", ".pdf", ".zip", ".tar", ".gz",
    ".exe", ".dll", ".so", ".dylib", ".pyc", ".db", ".sqlite3",
}

LANGUAGE_MAP = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".html": "HTML",
    ".css": "CSS",
    ".json": "JSON",
    ".yml": "YAML",
    ".yaml": "YAML",
    ".md": "Markdown",
    ".sql": "SQL",
    ".sh": "Shell",
    ".go": "Go",
    ".rs": "Rust",
    ".java": "Java",
    ".toml": "TOML",
    ".txt": "Text",
}

PY_IMPORT_RE = re.compile(r"^\s*(?:import|from)\s+([a-zA-Z0-9_\.]+)", re.MULTILINE)
PY_EXPORT_RE = re.compile(r"^(?:def|class)\s+([a-zA-Z_][a-zA-Z0-9_]*)", re.MULTILINE)
JS_IMPORT_RE = re.compile(r"""import\s+.*?\s+from\s+['"]([^'"]+)['"]""")
JS_EXPORT_RE = re.compile(r"export\s+(?:default\s+)?(?:function|class|const|let|var)\s+([a-zA-Z0-9_]+)")


class ScannerService:
    """High-performance directory scanner and metadata/dependency indexer."""

    MAX_FILE_BYTES = 1_000_000  # 1 MB text analysis cap

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = FileIndexRepository(db)

    def scan_workspace(self, workspace: Workspace) -> int:
        root = Path(workspace.local_path)
        if not root.exists():
            return 0

        records: list[IndexedFile] = []
        now = datetime.now(timezone.utc)

        for dirpath, dirnames, filenames in os.walk(root):
            # Prune excluded directories in-place for speed
            dirnames[:] = [d for d in dirnames if d not in EXCLUDED_DIRS and not d.startswith(".")]

            for filename in filenames:
                file_path = Path(dirpath) / filename
                ext = file_path.suffix.lower()
                if ext in BINARY_EXTENSIONS:
                    continue

                try:
                    stat = file_path.stat()
                except OSError:
                    continue

                rel_path = file_path.relative_to(root).as_posix()
                parent_dir = file_path.parent.relative_to(root).as_posix()
                if parent_dir == ".":
                    parent_dir = ""

                language = LANGUAGE_MAP.get(ext, "Other")
                line_count = 0
                imports: list[str] = []
                exports: list[str] = []

                if stat.st_size <= self.MAX_FILE_BYTES:
                    try:
                        text = file_path.read_text(encoding="utf-8", errors="ignore")
                        line_count = text.count("\n") + (1 if text else 0)
                        if language == "Python":
                            imports = sorted(set(PY_IMPORT_RE.findall(text)))[:50]
                            exports = sorted(set(PY_EXPORT_RE.findall(text)))[:50]
                        elif language in {"JavaScript", "TypeScript"}:
                            imports = sorted(set(JS_IMPORT_RE.findall(text)))[:50]
                            exports = sorted(set(JS_EXPORT_RE.findall(text)))[:50]
                    except OSError:
                        pass

                records.append(
                    IndexedFile(
                        workspace_id=workspace.id,
                        relative_path=rel_path[:600],
                        name=filename[:255],
                        parent_dir=parent_dir[:500],
                        extension=ext[:32],
                        language=language,
                        size_bytes=stat.st_size,
                        line_count=line_count,
                        imports_json=json.dumps(imports),
                        exports_json=json.dumps(exports),
                        file_created_at=datetime.fromtimestamp(stat.st_ctime, tz=timezone.utc),
                        file_modified_at=datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc),
                        indexed_at=now,
                    )
                )

        return self.repo.replace_workspace_index(workspace.id, records)
