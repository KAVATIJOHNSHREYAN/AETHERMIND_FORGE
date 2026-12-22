from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.phase19_21 import Organization
from app.models.phase22_24 import PluginRecord
from app.models.phase25_27 import AutomationWorkflow
from app.models.phase28_30 import FeatureFlag
from app.models.repository import Repository
from app.models.user import User
from app.models.workspace import Workspace


class AdminGovernanceService:
    """Enterprise administration console & platform governance."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_overview(self) -> dict:
        return {
            "users": self.db.scalar(select(func.count(User.id))) or 0,
            "organizations": self.db.scalar(select(func.count(Organization.id))) or 0,
            "repositories": self.db.scalar(select(func.count(Repository.id))) or 0,
            "workspaces": self.db.scalar(select(func.count(Workspace.id))) or 0,
            "plugins": self.db.scalar(select(func.count(PluginRecord.id))) or 0,
            "workflows": self.db.scalar(select(func.count(AutomationWorkflow.id))) or 0,
        }

    def set_feature_flag(self, key: str, enabled: bool, description: str = "") -> FeatureFlag:
        flag = self.db.scalar(select(FeatureFlag).where(FeatureFlag.key == key.strip()))
        if flag:
            flag.enabled = enabled
            if description:
                flag.description = description
        else:
            flag = FeatureFlag(key=key.strip(), enabled=enabled, description=description)
        self.db.add(flag)
        self.db.commit()
        self.db.refresh(flag)
        return flag

    def list_feature_flags(self) -> list[FeatureFlag]:
        return list(self.db.scalars(select(FeatureFlag).order_by(FeatureFlag.key.asc())).all())
