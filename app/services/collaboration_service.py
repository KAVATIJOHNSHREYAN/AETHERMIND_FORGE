from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.phase19_21 import ActivityLog, Notification, Organization, TeamMember


VALID_ROLES = {"Owner", "Admin", "Maintainer", "Developer", "Reviewer", "Viewer"}


class CollaborationService:
    """Manages organizations, RBAC team members, activity logs, and notifications."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create_organization(self, owner_id: int, name: str) -> Organization:
        org = Organization(name=name.strip(), owner_id=owner_id)
        self.db.add(org)
        self.db.commit()
        self.db.refresh(org)

        member = TeamMember(organization_id=org.id, user_id=owner_id, role="Owner")
        self.db.add(member)
        self.log_activity(owner_id, "created_organization", org.name)
        self.db.commit()
        return org

    def list_user_organizations(self, user_id: int) -> list[Organization]:
        stmt = (
            select(Organization)
            .join(TeamMember, TeamMember.organization_id == Organization.id)
            .where(TeamMember.user_id == user_id)
            .order_by(Organization.created_at.desc())
        )
        return list(self.db.scalars(stmt).all())

    def log_activity(self, user_id: int, action: str, target: str, details: str | None = None) -> ActivityLog:
        entry = ActivityLog(user_id=user_id, action=action, target=target, details=details)
        self.db.add(entry)
        self.db.commit()
        self.db.refresh(entry)
        return entry

    def notify(self, user_id: int, title: str) -> Notification:
        notif = Notification(user_id=user_id, title=title)
        self.db.add(notif)
        self.db.commit()
        self.db.refresh(notif)
        return notif

    def list_activity(self, user_id: int) -> list[ActivityLog]:
        stmt = select(ActivityLog).where(ActivityLog.user_id == user_id).order_by(ActivityLog.created_at.desc()).limit(25)
        return list(self.db.scalars(stmt).all())

    def list_notifications(self, user_id: int) -> list[Notification]:
        stmt = select(Notification).where(Notification.user_id == user_id).order_by(Notification.created_at.desc()).limit(20)
        return list(self.db.scalars(stmt).all())
