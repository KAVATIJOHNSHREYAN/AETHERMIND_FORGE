from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import encrypt_token
from app.models.phase25_27 import ExternalIntegration


class IntegrationHubService:
    """Manages encrypted external service integrations (Slack, Jira, GitHub, AWS, etc.)."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def add_integration(self, user_id: int, provider: str, name: str, secret_credential: str) -> ExternalIntegration:
        rec = ExternalIntegration(
            user_id=user_id,
            provider=provider.strip(),
            name=name.strip(),
            encrypted_credential=encrypt_token(secret_credential),
            status="connected",
        )
        self.db.add(rec)
        self.db.commit()
        self.db.refresh(rec)
        return rec

    def list_integrations(self, user_id: int) -> list[ExternalIntegration]:
        stmt = (
            select(ExternalIntegration)
            .where(ExternalIntegration.user_id == user_id)
            .order_by(ExternalIntegration.created_at.desc())
        )
        return list(self.db.scalars(stmt).all())
