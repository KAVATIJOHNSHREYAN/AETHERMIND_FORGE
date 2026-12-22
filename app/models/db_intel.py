from datetime import datetime, timezone
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class DatabaseIntelReport(Base):
    """Reconstructed logical data model, ER diagram, and schema optimizations."""

    __tablename__ = "database_intel_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    workspace_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    orm_detected: Mapped[str] = mapped_column(String(64), default="SQLAlchemy", nullable=False)
    total_tables: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_relationships: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tables_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    optimizations_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    mermaid_erd: Mapped[str] = mapped_column(Text, default="erDiagram", nullable=False)
    discovered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
