import json
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.architect_plan import ArchitectEvolutionPlan
from app.models.architecture import ArchitectureReport
from app.models.workspace import Workspace
from app.repositories.analysis_repository import AnalysisRepository
from app.repositories.file_index_repository import FileIndexRepository
from app.services.api_discovery_service import APIDiscoveryService
from app.services.db_intel_service import DatabaseIntelService
from app.services.security_intel_service import SecurityIntelService


class AIArchitectService:
    """Senior AI Software Architect for grounded system evolution planning."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.index_repo = FileIndexRepository(db)
        self.analysis_repo = AnalysisRepository(db)
        self.sec_svc = SecurityIntelService(db)
        self.api_svc = APIDiscoveryService(db)
        self.db_svc = DatabaseIntelService(db)

    def create_evolution_plan(
        self, user_id: int, workspace: Workspace, requirement: str
    ) -> ArchitectEvolutionPlan:
        files = self.index_repo.list_for_workspace(workspace.id, limit=1000)
        arch = self.db.scalar(
            select(ArchitectureReport).where(ArchitectureReport.workspace_id == workspace.id)
        )
        db_intel = self.db_svc.get_latest(workspace.id)
        api_report = self.api_svc.get_latest_report(workspace.id)
        analysis = self.analysis_repo.get_report_by_workspace(workspace.id)
        sec_hist = self.sec_svc.list_history(workspace.id)
        latest_sec = sec_hist[0] if sec_hist else None

        top_modules = sorted({f.parent_dir.split("/")[0] for f in files if f.parent_dir})[:8]
        pattern = arch.detected_pattern if arch else "Modular Architecture"
        tables_count = db_intel.total_tables if db_intel else 0
        endpoints_count = api_report.total_endpoints if api_report else 0
        quality = analysis.quality_score if analysis else "N/A"
        sec_score = latest_sec.security_score if latest_sec else "N/A"

        risks = [
            "Schema migration must be backward-compatible with existing records.",
            "Ensure new endpoints enforce authentication and input validation.",
        ]
        if latest_sec and latest_sec.high_count > 0:
            risks.append(f"Resolve {latest_sec.high_count} existing High-severity security findings before rollout.")

        strategy = f"""# System Evolution Strategy

## 1. Business / Feature Requirement
> {requirement.strip()}

## 2. Current System Baseline
- **Architecture:** {pattern}
- **Top Modules:** {', '.join(top_modules) if top_modules else 'Root'}
- **Database:** {tables_count} tables ({db_intel.orm_detected if db_intel else 'Not scanned'})
- **API Surface:** {endpoints_count} discovered endpoints
- **Code Quality / Security:** {quality} / {sec_score}

## 3. Recommended Implementation Strategy
1. **Domain & Database Layer:** Add or extend SQLAlchemy models and generate an Alembic migration.
2. **Service Layer:** Encapsulate business logic in dedicated service classes without polluting route handlers.
3. **API / Presentation Layer:** Expose validated endpoints/templates with authentication dependencies.
4. **Testing & Verification:** Add pytest unit and integration tests covering happy paths and edge cases.

## 4. Rollout & Rollback Plan
- **Rollout:** Apply Alembic migrations (`alembic upgrade head`), deploy behind health checks (`/api/v1/health`).
- **Rollback:** Revert application container and run `alembic downgrade -1` if schema rollback is required.
"""

        max_ver = self.db.scalar(
            select(func.coalesce(func.max(ArchitectEvolutionPlan.version_number), 0)).where(
                ArchitectEvolutionPlan.workspace_id == workspace.id
            )
        ) or 0

        plan = ArchitectEvolutionPlan(
            workspace_id=workspace.id,
            user_id=user_id,
            version_number=max_ver + 1,
            requirement=requirement.strip(),
            strategy_markdown=strategy.strip(),
            affected_modules_json=json.dumps(top_modules),
            risks_json=json.dumps(risks),
        )
        self.db.add(plan)
        self.db.commit()
        self.db.refresh(plan)
        return plan

    def list_plans(self, workspace_id: int) -> list[ArchitectEvolutionPlan]:
        stmt = (
            select(ArchitectEvolutionPlan)
            .where(ArchitectEvolutionPlan.workspace_id == workspace_id)
            .order_by(ArchitectEvolutionPlan.version_number.desc())
        )
        return list(self.db.scalars(stmt).all())

    def get_plan(self, plan_id: int, workspace_id: int) -> ArchitectEvolutionPlan | None:
        stmt = select(ArchitectEvolutionPlan).where(
            ArchitectEvolutionPlan.id == plan_id,
            ArchitectEvolutionPlan.workspace_id == workspace_id,
        )
        return self.db.scalar(stmt)
