from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class APIDiscoveryReport(Base):
    """Snapshot of discovered APIs in a workspace."""

    __tablename__ = "api_discovery_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    workspace_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    total_endpoints: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rest_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ws_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    graphql_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    discovered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class DiscoveredEndpoint(Base):
    """Individual discovered REST, GraphQL, or WebSocket endpoint."""

    __tablename__ = "discovered_endpoints"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    report_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("api_discovery_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    protocol: Mapped[str] = mapped_column(String(32), default="REST", nullable=False)
    method: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    path: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    handler_name: Mapped[str] = mapped_column(String(120), nullable=False)
    file_path: Mapped[str] = mapped_column(String(600), nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="General", nullable=False)
    auth_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    params_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    request_schema: Mapped[str | None] = mapped_column(String(255), nullable=True)
    response_schema: Mapped[str | None] = mapped_column(String(255), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
