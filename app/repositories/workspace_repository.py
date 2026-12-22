from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.repository import Repository
from app.models.workspace import Workspace


class WorkspaceRepository:
    """Data access layer for managed repository workspaces."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, workspace_id: int, user_id: int) -> Workspace | None:
        stmt = select(Workspace).where(
            Workspace.id == workspace_id,
            Workspace.user_id == user_id,
        )
        return self.db.scalar(stmt)

    def get_by_user_and_repo(self, user_id: int, repository_id: int) -> Workspace | None:
        stmt = select(Workspace).where(
            Workspace.user_id == user_id,
            Workspace.repository_id == repository_id,
        )
        return self.db.scalar(stmt)

    def list_for_user(self, user_id: int) -> list[tuple[Workspace, Repository]]:
        stmt = (
            select(Workspace, Repository)
            .join(Repository, Workspace.repository_id == Repository.id)
            .where(Workspace.user_id == user_id)
            .order_by(Workspace.updated_at.desc())
        )
        return list(self.db.execute(stmt).all())

    def save(self, workspace: Workspace) -> Workspace:
        self.db.add(workspace)
        self.db.commit()
        self.db.refresh(workspace)
        return workspace

    def delete(self, workspace: Workspace) -> None:
        self.db.delete(workspace)
        self.db.commit()
