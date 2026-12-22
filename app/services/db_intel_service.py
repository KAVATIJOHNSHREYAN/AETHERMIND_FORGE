import ast
import json
from pathlib import Path
import re
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.db_intel import DatabaseIntelReport
from app.models.workspace import Workspace
from app.repositories.file_index_repository import FileIndexRepository

SQL_CREATE_RE = re.compile(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`\"']?([a-zA-Z0-9_]+)[`\"']?", re.IGNORECASE)
PRISMA_MODEL_RE = re.compile(r"model\s+([A-Za-z0-9_]+)\s*\{")
FK_RE = re.compile(r"""ForeignKey\(\s*['"]([a-zA-Z0-9_]+)\.[a-zA-Z0-9_]+['"]""")


class DatabaseIntelService:
    """Reconstructs logical data models, Mermaid ERDs, and schema optimizations."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.index_repo = FileIndexRepository(db)

    def discover(self, workspace: Workspace) -> DatabaseIntelReport:
        files = self.index_repo.list_for_workspace(workspace.id, limit=2000)
        root = Path(workspace.local_path)

        tables: list[dict] = []
        relationships: list[tuple[str, str]] = []
        optimizations: list[str] = []
        orm_detected = "SQL / Generic"

        for idx_file in files:
            full_path = root / idx_file.relative_path
            if not full_path.exists():
                continue
            try:
                content = full_path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue

            if idx_file.language == "Python" and "__tablename__" in content:
                orm_detected = "SQLAlchemy"
                parsed_tables, parsed_rels, opts = self._parse_sqlalchemy(content, idx_file.relative_path)
                tables.extend(parsed_tables)
                relationships.extend(parsed_rels)
                optimizations.extend(opts)
            elif idx_file.name.endswith(".prisma"):
                orm_detected = "Prisma"
                for m in PRISMA_MODEL_RE.finditer(content):
                    tables.append({"name": m.group(1), "file": idx_file.relative_path, "columns": []})
            elif idx_file.extension == ".sql":
                for m in SQL_CREATE_RE.finditer(content):
                    tables.append({"name": m.group(1), "file": idx_file.relative_path, "columns": []})

        # Build Mermaid ER Diagram
        erd_lines = ["erDiagram"]
        for t in tables[:25]:
            tname = t["name"].replace("-", "_")
            erd_lines.append(f"  {tname} {{")
            for col in t.get("columns", [])[:8]:
                erd_lines.append(f"    string {col}")
            erd_lines.append("  }")
        for src, tgt in relationships[:30]:
            erd_lines.append(f"  {tgt} ||--o{{ {src} : references")

        if len(erd_lines) == 1:
            erd_lines.append("  NO_TABLES_DETECTED {\n    string info\n  }")

        report = DatabaseIntelReport(
            workspace_id=workspace.id,
            orm_detected=orm_detected,
            total_tables=len(tables),
            total_relationships=len(relationships),
            tables_json=json.dumps(tables),
            optimizations_json=json.dumps(sorted(set(optimizations))),
            mermaid_erd="\n".join(erd_lines),
        )
        self.db.add(report)
        self.db.commit()
        self.db.refresh(report)
        return report

    def _parse_sqlalchemy(self, source: str, rel_path: str) -> tuple[list[dict], list[tuple[str, str]], list[str]]:
        tables: list[dict] = []
        rels: list[tuple[str, str]] = []
        opts: list[str] = []
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return tables, rels, opts

        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            table_name = None
            cols: list[str] = []
            for stmt in node.body:
                if isinstance(stmt, ast.Assign):
                    for tgt in stmt.targets:
                        if isinstance(tgt, ast.Name) and tgt.id == "__tablename__" and isinstance(stmt.value, ast.Constant):
                            table_name = str(stmt.value.value)
                elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                    cols.append(stmt.target.id)
            if table_name:
                tables.append({"name": table_name, "file": rel_path, "columns": cols})
                class_src = ast.get_source_segment(source, node) or ""
                for fk_target in FK_RE.findall(class_src):
                    rels.append((table_name, fk_target))
                if "ForeignKey" in class_src and "index=True" not in class_src:
                    opts.append(f"Consider adding index=True on foreign key columns in {rel_path} ({table_name}).")
        return tables, rels, opts

    def get_latest(self, workspace_id: int) -> DatabaseIntelReport | None:
        stmt = (
            select(DatabaseIntelReport)
            .where(DatabaseIntelReport.workspace_id == workspace_id)
            .order_by(DatabaseIntelReport.discovered_at.desc())
        )
        return self.db.scalar(stmt)
