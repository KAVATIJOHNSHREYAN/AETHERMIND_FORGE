from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.phase22_24 import PluginRecord


class PluginService:
    """Manages isolated plugins, lifecycle, and configuration."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def install_plugin(self, name: str, version: str = "1.0.0", description: str = "") -> PluginRecord:
        existing = self.db.scalar(select(PluginRecord).where(PluginRecord.name == name.strip()))
        if existing:
            existing.version = version
            existing.description = description or existing.description
            self.db.add(existing)
            self.db.commit()
            self.db.refresh(existing)
            return existing

        plugin = PluginRecord(
            name=name.strip(),
            version=version,
            description=description,
            enabled=True,
        )
        self.db.add(plugin)
        self.db.commit()
        self.db.refresh(plugin)
        return plugin

    def toggle_plugin(self, plugin_id: int) -> PluginRecord | None:
        plugin = self.db.get(PluginRecord, plugin_id)
        if not plugin:
            return None
        plugin.enabled = not plugin.enabled
        self.db.add(plugin)
        self.db.commit()
        self.db.refresh(plugin)
        return plugin

    def list_plugins(self) -> list[PluginRecord]:
        return list(self.db.scalars(select(PluginRecord).order_by(PluginRecord.name.asc())).all())
