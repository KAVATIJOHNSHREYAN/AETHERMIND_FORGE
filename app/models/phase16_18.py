from datetime import datetime, timezone
from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class SemanticIndexEntry(Base):
    """Cached semantic search vector & snippet for a workspace file."""

    __tablename__ = "semantic_index_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    workspace_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    relative_path: Mapped[str] = mapped_column(String(600), nullable=False)
    language: Mapped[str] = mapped_column(String(64), default="Other", nullable=False)
    snippet: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tokens_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    indexed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class PRReviewReport(Base):
    """AI Pull Request / Branch Diff Review report."""

    __tablename__ = "pr_review_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    workspace_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    base_ref: Mapped[str] = mapped_column(String(120), default="HEAD~1", nullable=False)
    head_ref: Mapped[str] = mapped_column(String(120), default="HEAD", nullable=False)
    merge_readiness_score: Mapped[float] = mapped_column(Float, default=100.0, nullable=False)
    files_changed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    findings_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    summary_markdown: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class EnterpriseReport(Base):
    """Consolidated executive engineering report."""

    __tablename__ = "enterprise_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    workspace_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    title: Mapped[str] = mapped_column(String(255), default="Executive Engineering Report", nullable=False)
    content_markdown: Mapped[str] = mapped_column(Text, nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
