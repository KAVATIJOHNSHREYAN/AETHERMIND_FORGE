import platform
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.phase19_21 import BackgroundJob
from app.models.repository import Repository
from app.models.user import User
from app.models.workspace import Workspace


class OpsService:
    """Enterprise operations, system health, and observability metrics."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_system_metrics(self) -> dict:
        settings = get_settings()
        db_ok = True
        try:
            self.db.execute(text("SELECT 1"))
        except Exception:
            db_ok = False

        return {
            "app_name": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "python_version": platform.python_version(),
            "database_status": "healthy" if db_ok else "unavailable",
            "total_users": self.db.scalar(select(func.count(User.id))) or 0,
            "total_repositories": self.db.scalar(select(func.count(Repository.id))) or 0,
            "total_workspaces": self.db.scalar(select(func.count(Workspace.id))) or 0,
            "total_jobs": self.db.scalar(select(func.count(BackgroundJob.id))) or 0,
        }
