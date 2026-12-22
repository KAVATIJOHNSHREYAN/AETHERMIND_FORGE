from datetime import datetime, timezone
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class IndexedFile(Base):
    """Indexed source file metadata, language, and dependency relationships."""

    __tablename__ = "indexed_files"
    __table_args__ = (
        UniqueConstraint("workspace_id", "relative_path", name="uq_indexed_file_ws_path"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    workspace_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    relative_path: Mapped[str] = mapped_column(String(600), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    parent_dir: Mapped[str] = mapped_column(String(500), default="", nullable=False, index=True)
    extension: Mapped[str] = mapped_column(String(32), default="", nullable=False, index=True)
    language: Mapped[str] = mapped_column(String(64), default="Other", nullable=False, index=True)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    line_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    imports_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    exports_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    file_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    file_modified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    indexed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
