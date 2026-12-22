import html
import json
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.architecture import ArchitectureReport
from app.models.phase16_18 import EnterpriseReport
from app.models.repository import Repository
from app.models.workspace import Workspace
from app.repositories.analysis_repository import AnalysisRepository
from app.services.health_score_service import HealthScoreService
from app.services.security_intel_service import SecurityIntelService


class EnterpriseReportService:
    """Consolidates all platform intelligence into executive reports & exports."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.analysis_repo = AnalysisRepository(db)
        self.sec_svc = SecurityIntelService(db)
        self.health_svc = HealthScoreService(db)

    def generate(self, workspace: Workspace, title: str = "Executive Engineering Report") -> EnterpriseReport:
        repo = self.db.get(Repository, workspace.repository_id)
        repo_name = repo.full_name if repo else f"Workspace #{workspace.id}"
        arch = self.db.scalar(
            select(ArchitectureReport).where(ArchitectureReport.workspace_id == workspace.id)
        )
        analysis = self.analysis_repo.get_report_by_workspace(workspace.id)
        sec_hist = self.sec_svc.list_history(workspace.id)
        latest_sec = sec_hist[0] if sec_hist else None
        health_hist = self.health_svc.list_history(workspace.id)
        latest_health = health_hist[0] if health_hist else None

        payload = {
            "repository": repo_name,
            "branch": workspace.active_branch,
            "architecture": arch.detected_pattern if arch else "Not analyzed",
            "quality_score": analysis.quality_score if analysis else None,
            "security_score": latest_sec.security_score if latest_sec else None,
            "overall_health_score": latest_health.overall_score if latest_health else None,
        }

        md = f"""# {title} — {repo_name}

## Executive Summary
- **Repository:** {repo_name} (`{workspace.active_branch}`)
- **Architecture Pattern:** {payload['architecture']}
- **Code Quality Score:** {payload['quality_score'] or 'N/A'}
- **Security Score:** {payload['security_score'] or 'N/A'}
- **Overall Engineering Health:** {payload['overall_health_score'] or 'N/A'}
"""

        max_ver = self.db.scalar(
            select(func.coalesce(func.max(EnterpriseReport.version_number), 0)).where(
                EnterpriseReport.workspace_id == workspace.id
            )
        ) or 0

        report = EnterpriseReport(
            workspace_id=workspace.id,
            version_number=max_ver + 1,
            title=title,
            content_markdown=md.strip(),
            payload_json=json.dumps(payload),
        )
        self.db.add(report)
        self.db.commit()
        self.db.refresh(report)
        return report

    def list_reports(self, workspace_id: int) -> list[EnterpriseReport]:
        stmt = (
            select(EnterpriseReport)
            .where(EnterpriseReport.workspace_id == workspace_id)
            .order_by(EnterpriseReport.version_number.desc())
        )
        return list(self.db.scalars(stmt).all())

    def get_report(self, report_id: int, workspace_id: int) -> EnterpriseReport | None:
        stmt = select(EnterpriseReport).where(
            EnterpriseReport.id == report_id,
            EnterpriseReport.workspace_id == workspace_id,
        )
        return self.db.scalar(stmt)

    def export_html(self, report: EnterpriseReport) -> str:
        return (
            "<!DOCTYPE html><html><head><meta charset='UTF-8'>"
            f"<title>{html.escape(report.title)}</title></head>"
            f"<body style='font-family:system-ui;background:#050814;color:#e2e8f0;padding:40px;'>"
            f"<pre>{html.escape(report.content_markdown)}</pre></body></html>"
        )
