import json
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.ai_chat import AIConversation, AIMessage
from app.models.architecture import ArchitectureReport
from app.models.workspace import Workspace
from app.repositories.analysis_repository import AnalysisRepository
from app.repositories.file_index_repository import FileIndexRepository
from app.services.security_intel_service import SecurityIntelService


class AIEngineeringService:
    """Context-aware AI Engineering Assistant grounded in analyzed repository data."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.index_repo = FileIndexRepository(db)
        self.analysis_repo = AnalysisRepository(db)
        self.sec_svc = SecurityIntelService(db)

    def get_or_create_conversation(self, user_id: int, workspace_id: int) -> AIConversation:
        stmt = (
            select(AIConversation)
            .where(
                AIConversation.user_id == user_id,
                AIConversation.workspace_id == workspace_id,
            )
            .order_by(AIConversation.updated_at.desc())
        )
        conv = self.db.scalar(stmt)
        if not conv:
            conv = AIConversation(
                user_id=user_id,
                workspace_id=workspace_id,
                title="Repository Intelligence Session",
            )
            self.db.add(conv)
            self.db.commit()
            self.db.refresh(conv)
        return conv

    def list_messages(self, conversation_id: int) -> list[AIMessage]:
        stmt = (
            select(AIMessage)
            .where(AIMessage.conversation_id == conversation_id)
            .order_by(AIMessage.created_at.asc())
        )
        return list(self.db.scalars(stmt).all())

    def ask(self, user_id: int, workspace: Workspace, question: str) -> AIMessage:
        conv = self.get_or_create_conversation(user_id, workspace.id)
        user_msg = AIMessage(conversation_id=conv.id, role="user", content=question.strip())
        self.db.add(user_msg)
        self.db.commit()

        answer, refs = self._synthesize_grounded_answer(workspace, question)
        ai_msg = AIMessage(
            conversation_id=conv.id,
            role="assistant",
            content=answer,
            references_json=json.dumps(refs),
        )
        self.db.add(ai_msg)
        self.db.commit()
        self.db.refresh(ai_msg)
        return ai_msg

    def _synthesize_grounded_answer(self, workspace: Workspace, question: str) -> tuple[str, list[str]]:
        q = question.lower()
        files = self.index_repo.list_for_workspace(workspace.id, limit=500)
        if not files:
            from app.services.scanner_service import ScannerService
            ScannerService(self.db).scan_workspace(workspace)
            files = self.index_repo.list_for_workspace(workspace.id, limit=500)

        arch = self.db.scalar(
            select(ArchitectureReport).where(ArchitectureReport.workspace_id == workspace.id)
        )
        if not arch:
            from app.services.architecture_service import ArchitectureService
            arch = ArchitectureService(self.db).discover(workspace)

        analysis = self.analysis_repo.get_report_by_workspace(workspace.id)
        if not analysis:
            from app.services.static_analysis_service import StaticAnalysisService
            analysis = StaticAnalysisService(self.db).analyze_workspace(workspace)
        file_analyses = (
            self.analysis_repo.list_file_analyses(analysis.id, sort_by="complexity")
            if analysis
            else []
        )
        sec_history = self.sec_svc.list_history(workspace.id)
        if not sec_history:
            self.sec_svc.scan_workspace(workspace)
            sec_history = self.sec_svc.list_history(workspace.id)
        latest_sec = sec_history[0] if sec_history else None
        sec_findings = self.sec_svc.list_findings(latest_sec.id) if latest_sec else []

        refs: list[str] = []
        sections: list[str] = []

        if any(k in q for k in ("arch", "structure", "layer", "pattern", "flow")):
            if arch:
                layers = json.loads(arch.layers_json)
                circular = json.loads(arch.circular_deps_json)
                sections.append(
                    f"**Architecture Pattern:** {arch.detected_pattern} ({arch.confidence_score}% confidence).\n"
                    f"**Layers:** {', '.join(layers) if layers else 'N/A'}.\n"
                    f"**Circular Dependencies:** {len(circular)} detected."
                )
                refs.append("ArchitectureReport")
            else:
                sections.append("Architecture discovery has not been run yet for this workspace. Run **Discover Architecture** first.")

        if any(k in q for k in ("complex", "refactor", "quality", "maintain", "performance")):
            if analysis and file_analyses:
                top_complex = file_analyses[:3]
                lines = [
                    f"- `{fa.relative_path}` (Complexity: {fa.cyclomatic_complexity}, Maintainability: {fa.maintainability_index})"
                    for fa in top_complex
                ]
                sections.append(
                    f"**Code Quality Score:** {analysis.quality_score}/100 (Avg Complexity: {analysis.avg_complexity}).\n"
                    f"**Highest-Complexity Modules (Refactor Priority):**\n" + "\n".join(lines)
                )
                refs.extend([fa.relative_path for fa in top_complex])
            else:
                sections.append("Static code analysis has not been run yet. Run **Analyze** to identify complex modules.")

        if any(k in q for k in ("sec", "vuln", "secret", "risk", "auth", "depend")):
            if latest_sec:
                top_sec = sec_findings[:3]
                sec_lines = [
                    f"- [{f.severity}] `{f.file_path}:{f.line_number}` — {f.title}"
                    for f in top_sec
                ]
                sections.append(
                    f"**Security Score:** {latest_sec.security_score}/100 "
                    f"(Critical: {latest_sec.critical_count}, High: {latest_sec.high_count}, Medium: {latest_sec.medium_count}).\n"
                    + ("**Top Findings:**\n" + "\n".join(sec_lines) if sec_lines else "No security findings detected.")
                )
                refs.extend([f.file_path for f in top_sec])
            else:
                sections.append("Security scan has not been run yet. Run **Security Scan** to inspect secrets and dependencies.")

        if not sections:
            lang_stats = self.index_repo.get_language_distribution(workspace.id)
            lang_summary = ", ".join(f"{lang} ({cnt})" for lang, cnt, _ in lang_stats[:4]) or "No files indexed"
            sections.append(
                f"**Repository Summary:** {len(files)} indexed files on branch `{workspace.active_branch}`.\n"
                f"**Languages:** {lang_summary}.\n"
                f"Ask about **architecture**, **complexity/refactoring**, or **security risks** for deeper grounded insights."
            )
            refs.extend([f.relative_path for f in files[:3]])

        return "\n\n".join(sections), sorted(set(refs))
