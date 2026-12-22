import json
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.architecture import ArchitectureReport
from app.models.refactoring import RefactoringItem, RefactoringPlan
from app.models.workspace import Workspace
from app.repositories.analysis_repository import AnalysisRepository
from app.repositories.file_index_repository import FileIndexRepository
from app.services.security_intel_service import SecurityIntelService


class RefactoringPlannerService:
    """Generates prioritized, grounded engineering refactoring roadmaps."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.index_repo = FileIndexRepository(db)
        self.analysis_repo = AnalysisRepository(db)
        self.sec_svc = SecurityIntelService(db)

    def generate_plan(self, workspace: Workspace) -> RefactoringPlan:
        files = self.index_repo.list_for_workspace(workspace.id, limit=2000)
        arch = self.db.scalar(
            select(ArchitectureReport).where(ArchitectureReport.workspace_id == workspace.id)
        )
        analysis = self.analysis_repo.get_report_by_workspace(workspace.id)
        file_analyses = (
            self.analysis_repo.list_file_analyses(analysis.id, sort_by="complexity")
            if analysis
            else []
        )
        sec_history = self.sec_svc.list_history(workspace.id)
        latest_sec = sec_history[0] if sec_history else None
        sec_findings = self.sec_svc.list_findings(latest_sec.id) if latest_sec else []

        items: list[RefactoringItem] = []

        # P0: Critical & High Security Findings
        for f in sec_findings:
            if f.severity in {"Critical", "High"}:
                items.append(
                    RefactoringItem(
                        priority="P0",
                        category="Security Enhancement",
                        target_file=f.file_path,
                        title=f"Remediate {f.title}",
                        why=f.description,
                        violated_principle="Secure by Design / Least Privilege",
                        how_to_improve=f.remediation,
                        effort="Low (1-2h)",
                        expected_benefit="Eliminates high-severity security exposure.",
                        risks="Minimal; verify environment variable or secret loading.",
                    )
                )

        # P1: Circular Dependencies
        if arch:
            circular = json.loads(arch.circular_deps_json)
            for cycle in circular[:3]:
                items.append(
                    RefactoringItem(
                        priority="P1",
                        category="Architecture Improvement",
                        target_file=" -> ".join(cycle),
                        title="Break Circular Module Dependency",
                        why=f"Circular dependency detected: {' -> '.join(cycle)}.",
                        violated_principle="Acyclic Dependencies Principle (ADP)",
                        how_to_improve="Extract shared interfaces or types into a lower-level core/domain module.",
                        effort="Medium (3-5h)",
                        expected_benefit="Improves modularity, testability, and startup reliability.",
                        risks="Import path updates across dependent modules.",
                    )
                )

        # P1/P2: High Complexity Files
        for fa in file_analyses[:3]:
            if fa.cyclomatic_complexity >= 5 or fa.maintainability_index < 65:
                prio = "P1" if fa.cyclomatic_complexity >= 10 else "P2"
                items.append(
                    RefactoringItem(
                        priority=prio,
                        category="Maintainability",
                        target_file=fa.relative_path,
                        title=f"Reduce Complexity in {fa.relative_path}",
                        why=f"Cyclomatic complexity is {fa.cyclomatic_complexity} and Maintainability Index is {fa.maintainability_index}.",
                        violated_principle="Single Responsibility Principle (SRP)",
                        how_to_improve="Split large functions into smaller, single-purpose helpers with early returns.",
                        effort="Medium (2-4h)",
                        expected_benefit="Reduces bug density and speeds up code reviews.",
                        risks="Requires regression tests before extracting helpers.",
                    )
                )

        # P2: Testing Coverage
        test_files = [f for f in files if "test" in f.relative_path.lower()]
        if not test_files and files:
            items.append(
                RefactoringItem(
                    priority="P2",
                    category="Testing Improvements",
                    target_file="tests/",
                    title="Establish Automated Test Suite",
                    why="No test files were detected in the repository.",
                    violated_principle="Continuous Verification",
                    how_to_improve="Add pytest/unit tests covering core services and API endpoints.",
                    effort="High (1-2d)",
                    expected_benefit="Prevents regressions during refactoring.",
                    risks="None.",
                )
            )

        # P3: Documentation Quality
        if analysis and analysis.doc_coverage_pct < 50.0:
            items.append(
                RefactoringItem(
                    priority="P3",
                    category="Documentation Quality",
                    target_file="README.md",
                    title="Improve Docstring & Module Documentation",
                    why=f"Docstring coverage is {analysis.doc_coverage_pct}%.",
                    violated_principle="Self-Documenting & Maintainable Codebase",
                    how_to_improve="Add concise docstrings to public classes/functions and generate README.md.",
                    effort="Low (1-2h)",
                    expected_benefit="Faster onboarding for new engineers.",
                    risks="None.",
                )
            )

        for idx, item in enumerate(items, start=1):
            item.implementation_order = idx

        max_ver = self.db.scalar(
            select(func.coalesce(func.max(RefactoringPlan.version_number), 0)).where(
                RefactoringPlan.workspace_id == workspace.id
            )
        ) or 0

        plan = RefactoringPlan(
            workspace_id=workspace.id,
            version_number=max_ver + 1,
            total_items=len(items),
        )
        self.db.add(plan)
        self.db.commit()
        self.db.refresh(plan)

        for item in items:
            item.plan_id = plan.id
        if items:
            self.db.add_all(items)
            self.db.commit()

        return plan

    def list_plans(self, workspace_id: int) -> list[RefactoringPlan]:
        stmt = (
            select(RefactoringPlan)
            .where(RefactoringPlan.workspace_id == workspace_id)
            .order_by(RefactoringPlan.version_number.desc())
        )
        return list(self.db.scalars(stmt).all())

    def get_plan(self, plan_id: int, workspace_id: int) -> RefactoringPlan | None:
        stmt = select(RefactoringPlan).where(
            RefactoringPlan.id == plan_id,
            RefactoringPlan.workspace_id == workspace_id,
        )
        return self.db.scalar(stmt)

    def list_items(self, plan_id: int, search: str = "") -> list[RefactoringItem]:
        stmt = select(RefactoringItem).where(RefactoringItem.plan_id == plan_id)
        if search.strip():
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                RefactoringItem.title.ilike(term)
                | RefactoringItem.target_file.ilike(term)
                | RefactoringItem.category.ilike(term)
            )
        return list(self.db.scalars(stmt.order_by(RefactoringItem.implementation_order.asc())).all())
