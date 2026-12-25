import json
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.architecture import ArchitectureReport
from app.models.documentation import DocumentationVersion
from app.models.health_snapshot import EngineeringHealthSnapshot
from app.models.repository import Repository
from app.models.workspace import Workspace
from app.repositories.analysis_repository import AnalysisRepository
from app.repositories.file_index_repository import FileIndexRepository
from app.services.architecture_service import ArchitectureService
from app.services.scanner_service import ScannerService
from app.services.security_intel_service import SecurityIntelService
from app.services.static_analysis_service import StaticAnalysisService
from app.utils.logger import get_logger

logger = get_logger(__name__)


class HealthScoreService:
    """Deterministic engineering health scoring, explanations, and comparisons."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.index_repo = FileIndexRepository(db)
        self.analysis_repo = AnalysisRepository(db)
        self.sec_svc = SecurityIntelService(db)

    def compute_snapshot(self, workspace: Workspace) -> EngineeringHealthSnapshot:
        files = self.index_repo.list_for_workspace(workspace.id, limit=2000)
        if not files:
            try:
                ScannerService(self.db).scan_workspace(workspace)
                files = self.index_repo.list_for_workspace(workspace.id, limit=2000)
            except Exception as exc:
                logger.warning("Auto-scan before health score failed for workspace %s: %s", workspace.id, exc)

        filenames = {f.name.lower() for f in files}
        paths = [f.relative_path.lower() for f in files]

        arch = self.db.scalar(
            select(ArchitectureReport).where(ArchitectureReport.workspace_id == workspace.id)
        )
        if not arch and files:
            try:
                arch = ArchitectureService(self.db).discover_architecture(workspace)
            except Exception as exc:
                logger.warning("Auto-architecture discovery failed for workspace %s: %s", workspace.id, exc)

        analysis = self.analysis_repo.get_report_by_workspace(workspace.id)
        if not analysis and files:
            try:
                analysis = StaticAnalysisService(self.db).analyze_workspace(workspace)
            except Exception as exc:
                logger.warning("Auto-static analysis failed for workspace %s: %s", workspace.id, exc)

        sec_history = self.sec_svc.list_history(workspace.id)
        latest_sec = sec_history[0] if sec_history else None
        if not latest_sec and files:
            try:
                latest_sec = self.sec_svc.scan_workspace(workspace)
            except Exception as exc:
                logger.warning("Auto-security scan failed for workspace %s: %s", workspace.id, exc)

        has_docs = bool(
            self.db.scalar(
                select(DocumentationVersion.id).where(DocumentationVersion.workspace_id == workspace.id)
            )
        )

        # 1. Architecture
        if arch:
            circular = json.loads(arch.circular_deps_json)
            arch_score = max(0.0, round(arch.confidence_score - len(circular) * 10.0, 1))
            arch_exp = f"{arch.detected_pattern} ({arch.confidence_score}% confidence), {len(circular)} circular deps."
        else:
            arch_score = 50.0
            arch_exp = "Architecture discovery not yet run (baseline 50.0)."

        # 2. Maintainability & 3. Complexity
        if analysis:
            maint_score = round(analysis.maintainability_index, 1)
            comp_score = round(
                max(10.0, min(100.0, 100.0 - max(0.0, analysis.avg_complexity - 3.0) * 4.5)),
                1,
            )
            maint_exp = f"Maintainability Index {analysis.maintainability_index}/100 across {analysis.files_analyzed} files."
            comp_exp = f"Average cyclomatic complexity is {analysis.avg_complexity} across {analysis.files_analyzed} analyzed files."
        else:
            maint_score = 60.0
            comp_score = 60.0
            maint_exp = "Static analysis not yet run (baseline 60.0)."
            comp_exp = "Static analysis not yet run (baseline 60.0)."

        # 4. Documentation
        doc_cov = analysis.doc_coverage_pct if analysis else 0.0
        readme_bonus = 30.0 if ("readme.md" in filenames or has_docs) else 0.0
        doc_score = round(min(100.0, doc_cov * 0.7 + readme_bonus), 1)
        doc_exp = f"Docstring coverage {doc_cov}% + {'README/Docs present' if readme_bonus else 'no README'}."

        # 5. Dependency & 6. Security
        if latest_sec:
            sec_score = round(latest_sec.security_score, 1)
            deps = json.loads(latest_sec.dependencies_json)
            dep_score = round(max(40.0, 100.0 - latest_sec.medium_count * 5.0), 1) if deps else 80.0
            sec_exp = f"Security score {sec_score}/100 (Critical: {latest_sec.critical_count}, High: {latest_sec.high_count})."
            dep_exp = f"{len(deps)} dependencies inspected."
        else:
            sec_score = 60.0
            dep_score = 70.0
            sec_exp = "Security scan not yet run (baseline 60.0)."
            dep_exp = "Security scan not yet run (baseline 70.0)."

        # 7. Organization
        top_dirs = {f.parent_dir.split("/")[0] for f in files if f.parent_dir}
        org_score = round(min(100.0, 50.0 + len(top_dirs) * 10.0), 1)
        org_exp = f"{len(top_dirs)} top-level modules/directories."

        # 8. Testing
        test_files = [p for p in paths if "test" in p or "spec" in p]
        test_score = round(min(100.0, 30.0 + len(test_files) * 15.0), 1) if test_files else 20.0
        test_exp = f"{len(test_files)} test/spec files detected."

        # 9. Configuration
        cfg_signals = sum(
            1
            for name in (
                ".env.example",
                ".gitignore",
                "dockerfile",
                "docker-compose.yml",
                "render.yaml",
                "requirements.txt",
                "pyproject.toml",
                "package.json",
                "tsconfig.json",
                "vite.config.js",
                "vite.config.ts",
                "next.config.js",
                "next.config.mjs",
                "index.html",
            )
            if name in filenames
        )
        cfg_score = round(min(100.0, 25.0 + cfg_signals * 15.0), 1)
        cfg_exp = f"{cfg_signals} real configuration/manifest files detected in repository."

        overall = round(
            (arch_score + maint_score + comp_score + doc_score + dep_score + sec_score + org_score + test_score + cfg_score) / 9.0,
            1,
        )

        explanations = {
            "Architecture": arch_exp,
            "Maintainability": maint_exp,
            "Complexity": comp_exp,
            "Documentation": doc_exp,
            "Dependencies": dep_exp,
            "Security": sec_exp,
            "Organization": org_exp,
            "Testing": test_exp,
            "Configuration": cfg_exp,
        }

        recommendations: list[str] = []
        if test_score < 60:
            recommendations.append("Add automated unit and integration tests under tests/ to raise testing quality.")
        if doc_score < 70:
            recommendations.append("Add module/function docstrings and generate a README.md.")
        if sec_score < 80:
            recommendations.append("Resolve High/Critical security findings and remove any hardcoded secrets.")
        if comp_score < 75:
            recommendations.append("Refactor high-complexity functions into smaller, single-purpose helpers.")
        if not recommendations:
            recommendations.append("Engineering health is strong. Continue monitoring on future commits.")

        snapshot = EngineeringHealthSnapshot(
            workspace_id=workspace.id,
            overall_score=overall,
            architecture_score=arch_score,
            maintainability_score=maint_score,
            complexity_score=comp_score,
            documentation_score=doc_score,
            dependency_score=dep_score,
            security_score=sec_score,
            organization_score=org_score,
            testing_score=test_score,
            config_score=cfg_score,
            explanations_json=json.dumps(explanations),
            recommendations_json=json.dumps(recommendations),
        )
        self.db.add(snapshot)
        self.db.commit()
        self.db.refresh(snapshot)
        return snapshot

    def list_history(self, workspace_id: int) -> list[EngineeringHealthSnapshot]:
        stmt = (
            select(EngineeringHealthSnapshot)
            .where(EngineeringHealthSnapshot.workspace_id == workspace_id)
            .order_by(EngineeringHealthSnapshot.created_at.desc())
            .limit(10)
        )
        return list(self.db.scalars(stmt).all())

    def compare_user_workspaces(self, user_id: int) -> list[dict]:
        """Return latest health snapshot per workspace for side-by-side comparison."""
        rows = self.db.execute(
            select(Workspace, Repository)
            .join(Repository, Workspace.repository_id == Repository.id)
            .where(Workspace.user_id == user_id)
        ).all()
        comparisons: list[dict] = []
        for ws, repo in rows:
            hist = self.list_history(ws.id)
            comparisons.append(
                {
                    "workspace": ws,
                    "repo": repo,
                    "snapshot": hist[0] if hist else None,
                }
            )
        return comparisons
