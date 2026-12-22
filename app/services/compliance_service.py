import hashlib
import secrets
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.phase22_24 import APIKeyRecord, SecurityAuditEvent


class ComplianceService:
    """Enterprise security auditing, API key management, and compliance reporting."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def log_event(self, user_id: int | None, event_type: str, details: str = "", ip: str = "127.0.0.1") -> SecurityAuditEvent:
        ev = SecurityAuditEvent(
            user_id=user_id,
            event_type=event_type,
            ip_address=ip,
            details=details,
        )
        self.db.add(ev)
        self.db.commit()
        self.db.refresh(ev)
        return ev

    def create_api_key(self, user_id: int, name: str) -> tuple[APIKeyRecord, str]:
        raw_key = f"amf_{secrets.token_urlsafe(24)}"
        key_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
        rec = APIKeyRecord(
            user_id=user_id,
            name=name.strip(),
            key_prefix=raw_key[:10],
            key_hash=key_hash,
        )
        self.db.add(rec)
        self.db.commit()
        self.db.refresh(rec)
        self.log_event(user_id, "api_key_created", f"Created API key '{rec.name}'")
        return rec, raw_key

    def list_api_keys(self, user_id: int) -> list[APIKeyRecord]:
        stmt = select(APIKeyRecord).where(APIKeyRecord.user_id == user_id).order_by(APIKeyRecord.created_at.desc())
        return list(self.db.scalars(stmt).all())

    def list_audit_events(self, limit: int = 30) -> list[SecurityAuditEvent]:
        stmt = select(SecurityAuditEvent).order_by(SecurityAuditEvent.created_at.desc()).limit(limit)
        return list(self.db.scalars(stmt).all())
