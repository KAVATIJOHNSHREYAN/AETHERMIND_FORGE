import json
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.phase25_27 import CopilotSession
from app.models.workspace import Workspace
from app.services.ai_engineering_service import AIEngineeringService


class CopilotService:
    """Flagship AI Engineering Copilot combining all repository intelligence."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.ai_svc = AIEngineeringService(db)

    def ask_copilot(self, user_id: int, workspace: Workspace, question: str) -> CopilotSession:
        answer, citations = self.ai_svc._synthesize_grounded_answer(workspace, question)
        session = CopilotSession(
            user_id=user_id,
            workspace_id=workspace.id,
            question=question.strip(),
            answer_markdown=answer,
            citations_json=json.dumps(citations),
        )
        self.db.add(session)
        self.db.commit()
        self.db.refresh(session)
        return session

    def list_sessions(self, user_id: int, workspace_id: int) -> list[CopilotSession]:
        stmt = (
            select(CopilotSession)
            .where(
                CopilotSession.user_id == user_id,
                CopilotSession.workspace_id == workspace_id,
            )
            .order_by(CopilotSession.created_at.desc())
            .limit(20)
        )
        return list(self.db.scalars(stmt).all())
