from datetime import datetime, timezone
import json
from pathlib import Path
import re
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.indexed_file import IndexedFile
from app.models.security_scan import SecurityFinding, SecurityScanReport
from app.models.workspace import Workspace
from app.repositories.file_index_repository import FileIndexRepository

SECRET_PATTERNS = [
    ("Critical", "Exposed AWS Access Key", re.compile(r"AKIA[0-9A-Z]{16}"), "Revoke the key in AWS IAM and move credentials to environment variables."),
    ("Critical", "Exposed GitHub Token", re.compile(r"\bgh[pou]_[A-Za-z0-9_]{20,}\b"), "Revoke the GitHub token immediately and use OAuth or secrets manager."),
    ("High", "Hardcoded Secret or API Key", re.compile(r"""(?:api_key|secret_key|password|token)\s*=\s*['"][^'"]{10,}['"]""", re.IGNORECASE), "Load secrets from environment variables or a vault instead of hardcoding."),
]

CODE_PATTERNS = [
    ("High", "Dynamic Code Execution (eval/exec)", re.compile(r"\b(?:eval|exec)\s*\("), "Avoid eval/exec on untrusted input; use safe parsers or ast.literal_eval."),
    ("High", "Subprocess with shell=True", re.compile(r"subprocess\.[a-zA-Z_]+\([^)]*shell\s*=\s*True"), "Pass argument lists with shell=False to prevent command injection."),
    ("Medium", "TLS Verification Disabled", re.compile(r"verify\s*=\s*False"), "Enable TLS certificate verification in production HTTP clients."),
    ("Low", "Insecure HTTP URL", re.compile(r"http://(?!localhost|127\.0\.0\.1|0\.0\.0\.0)"), "Prefer HTTPS for external network communication."),
]

KNOWN_RISKY_PACKAGES = {
    "pyyaml": ("Medium", "Ensure yaml.safe_load is used instead of yaml.load."),
    "pickle": ("High", "Avoid deserializing untrusted data with pickle."),
    "lodash": ("Low", "Ensure lodash >= 4.17.21 to avoid prototype pollution."),
}


class SecurityIntelService:
    """Non-destructive security & dependency intelligence scanner."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.index_repo = FileIndexRepository(db)

    def scan_workspace(self, workspace: Workspace) -> SecurityScanReport:
        files: list[IndexedFile] = self.index_repo.list_for_workspace(workspace.id, limit=2000)
        root = Path(workspace.local_path)

        seen_keys: set[tuple] = set()
        findings: list[SecurityFinding] = []
        dependencies: list[dict] = []

        def add_finding(severity: str, category: str, file_path: str, line_no: int, title: str, desc: str, rem: str) -> None:
            key = (severity, category, file_path, line_no, title)
            if key in seen_keys:
                return
            seen_keys.add(key)
            findings.append(
                SecurityFinding(
                    severity=severity,
                    category=category,
                    file_path=file_path,
                    line_number=line_no,
                    title=title,
                    description=desc,
                    remediation=rem,
                )
            )

        for idx_file in files:
            full_path = root / idx_file.relative_path
            if not full_path.exists():
                continue

            try:
                content = full_path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue

            # 1. Dependency manifest analysis
            if idx_file.name == "requirements.txt":
                for line_no, raw in enumerate(content.splitlines(), start=1):
                    line = raw.strip()
                    if not line or line.startswith("#"):
                        continue
                    pkg = re.split(r"[=<>!~]", line)[0].strip().lower()
                    dependencies.append({"name": pkg, "spec": line, "ecosystem": "PyPI"})
                    if pkg in KNOWN_RISKY_PACKAGES:
                        sev, rem = KNOWN_RISKY_PACKAGES[pkg]
                        add_finding(sev, "dependency", idx_file.relative_path, line_no, f"Dependency advisory: {pkg}", f"Package '{line}' requires security review.", rem)
            elif idx_file.name == "package.json":
                try:
                    pkg_json = json.loads(content)
                    for section in ("dependencies", "devDependencies"):
                        for pkg, ver in pkg_json.get(section, {}).items():
                            dependencies.append({"name": pkg, "spec": str(ver), "ecosystem": "npm"})
                            if pkg.lower() in KNOWN_RISKY_PACKAGES:
                                sev, rem = KNOWN_RISKY_PACKAGES[pkg.lower()]
                                add_finding(sev, "dependency", idx_file.relative_path, 1, f"Dependency advisory: {pkg}", f"npm package '{pkg}@{ver}' flagged for review.", rem)
                except json.JSONDecodeError:
                    pass

            # 2. Secret & code scanning (skip test fixtures and .env.example)
            if idx_file.relative_path.startswith("tests/") or idx_file.name == ".env.example":
                continue

            for line_no, line in enumerate(content.splitlines(), start=1):
                if "change-me" in line.lower() or "example" in line.lower():
                    continue
                for sev, title, pattern, rem in SECRET_PATTERNS:
                    if pattern.search(line):
                        add_finding(sev, "secret", idx_file.relative_path, line_no, title, f"Potential secret detected at line {line_no}.", rem)
                for sev, title, pattern, rem in CODE_PATTERNS:
                    if pattern.search(line):
                        add_finding(sev, "code", idx_file.relative_path, line_no, title, f"Insecure pattern detected at line {line_no}.", rem)

        counts = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0, "Informational": 0}
        for f in findings:
            counts[f.severity] = counts.get(f.severity, 0) + 1

        penalty = (
            counts["Critical"] * 20
            + counts["High"] * 10
            + counts["Medium"] * 4
            + counts["Low"] * 1
        )
        score = round(max(0.0, min(100.0, 100.0 - penalty)), 1)

        report = SecurityScanReport(
            workspace_id=workspace.id,
            status="completed",
            security_score=score,
            critical_count=counts["Critical"],
            high_count=counts["High"],
            medium_count=counts["Medium"],
            low_count=counts["Low"],
            info_count=counts["Informational"],
            dependencies_json=json.dumps(dependencies[:200]),
            scanned_at=datetime.now(timezone.utc),
        )
        self.db.add(report)
        self.db.commit()
        self.db.refresh(report)

        for f in findings:
            f.report_id = report.id
        if findings:
            self.db.add_all(findings)
            self.db.commit()

        return report

    def list_history(self, workspace_id: int) -> list[SecurityScanReport]:
        stmt = (
            select(SecurityScanReport)
            .where(SecurityScanReport.workspace_id == workspace_id)
            .order_by(SecurityScanReport.scanned_at.desc())
            .limit(10)
        )
        return list(self.db.scalars(stmt).all())

    def list_findings(self, report_id: int, severity: str = "", search: str = "") -> list[SecurityFinding]:
        stmt = select(SecurityFinding).where(SecurityFinding.report_id == report_id)
        if severity:
            stmt = stmt.where(SecurityFinding.severity == severity)
        if search.strip():
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                SecurityFinding.title.ilike(term) | SecurityFinding.file_path.ilike(term)
            )
        return list(self.db.scalars(stmt).all())
