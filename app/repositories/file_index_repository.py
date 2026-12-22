from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.models.indexed_file import IndexedFile


class FileIndexRepository:
    """Data access layer for indexed workspace files and language stats."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def replace_workspace_index(self, workspace_id: int, records: list[IndexedFile]) -> int:
        """Replace all indexed files for a workspace atomically (no duplicates)."""
        self.db.execute(delete(IndexedFile).where(IndexedFile.workspace_id == workspace_id))
        if records:
            self.db.add_all(records)
        self.db.commit()
        return len(records)

    def list_for_workspace(
        self,
        workspace_id: int,
        *,
        search: str = "",
        limit: int = 500,
    ) -> list[IndexedFile]:
        stmt = select(IndexedFile).where(IndexedFile.workspace_id == workspace_id)
        if search.strip():
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    IndexedFile.relative_path.ilike(term),
                    IndexedFile.language.ilike(term),
                    IndexedFile.name.ilike(term),
                )
            )
        return list(
            self.db.scalars(
                stmt.order_by(IndexedFile.parent_dir.asc(), IndexedFile.name.asc()).limit(limit)
            ).all()
        )

    def get_language_distribution(self, workspace_id: int) -> list[tuple[str, int, int]]:
        """Return (language, file_count, total_lines) ordered by file_count desc."""
        stmt = (
            select(
                IndexedFile.language,
                func.count(IndexedFile.id).label("file_count"),
                func.coalesce(func.sum(IndexedFile.line_count), 0).label("total_lines"),
            )
            .where(IndexedFile.workspace_id == workspace_id)
            .group_by(IndexedFile.language)
            .order_by(func.count(IndexedFile.id).desc())
        )
        return list(self.db.execute(stmt).all())
