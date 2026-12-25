from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.phase22_24 import PluginRecord


SUGGESTED_PLUGINS = [
    {
        "name": "sonarqube-bridge",
        "version": "1.2.0",
        "category": "Code Quality",
        "description": "Syncs static analysis findings and quality gates with SonarQube.",
    },
    {
        "name": "snyk-vuln-scanner",
        "version": "2.0.1",
        "category": "Security",
        "description": "Enriches dependency advisories with CVE severity data and fix PR hints.",
    },
    {
        "name": "slack-alert-hook",
        "version": "1.1.0",
        "category": "Notifications",
        "description": "Posts scan completions, Critical security alerts, and PR reviews to Slack.",
    },
    {
        "name": "jira-refactor-sync",
        "version": "1.0.4",
        "category": "Project Mgmt",
        "description": "Exports P0/P1 refactoring roadmap items directly into Jira epics and tickets.",
    },
    {
        "name": "openapi-spec-exporter",
        "version": "1.3.0",
        "category": "API Intelligence",
        "description": "Converts discovered REST endpoints into downloadable OpenAPI 3.1 specs.",
    },
    {
        "name": "prometheus-metrics",
        "version": "1.0.0",
        "category": "Observability",
        "description": "Exposes workspace health scores, scan latencies, and job queue metrics.",
    },
]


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

    def list_suggested_plugins(self) -> list[dict]:
        installed_names = {p.name for p in self.list_plugins()}
        return [
            {**item, "installed": item["name"] in installed_names}
            for item in SUGGESTED_PLUGINS
        ]
