from dataclasses import dataclass


@dataclass(frozen=True)
class PlatformFeature:
    """Represents a core capability card on the landing page."""

    title: str
    description: str
    icon: str
    badge: str


@dataclass(frozen=True)
class PlatformMetric:
    """Represents a live telemetry metric for the hero stats partial."""

    label: str
    value: str
    delta: str
    icon: str


def get_platform_features() -> list[PlatformFeature]:
    """Return the core engineering intelligence capabilities."""
    return [
        PlatformFeature(
            title="Repository Telemetry",
            description=(
                "Real-time commit velocity, PR cycle time, and code churn "
                "analytics across every tracked GitHub repository."
            ),
            icon="activity",
            badge="Live Sync",
        ),
        PlatformFeature(
            title="Architecture & Dependency Graph",
            description=(
                "Automated module mapping, hotspot detection, and structural "
                "health scoring powered by AST and Git history."
            ),
            icon="git-branch",
            badge="Deep Scan",
        ),
        PlatformFeature(
            title="DORA & Delivery Metrics",
            description=(
                "Track deployment frequency, lead time for changes, change "
                "failure rate, and MTTR in one unified command center."
            ),
            icon="gauge",
            badge="Enterprise",
        ),
        PlatformFeature(
            title="Contributor Intelligence",
            description=(
                "Identify bus-factor risks, review bottlenecks, and domain "
                "ownership patterns without micromanagement."
            ),
            icon="users",
            badge="Insights",
        ),
        PlatformFeature(
            title="AI-Assisted PR Triage",
            description=(
                "Surface high-risk pull requests, regression signals, and "
                "test-coverage gaps before they hit production."
            ),
            icon="sparkles",
            badge="AI Engine",
        ),
        PlatformFeature(
            title="PostgreSQL & Alembic Core",
            description=(
                "Built on an enterprise SQLAlchemy + Alembic foundation with "
                "strict schema migrations and containerized deployment."
            ),
            icon="database",
            badge="Production",
        ),
    ]


def get_hero_metrics() -> list[PlatformMetric]:
    """Return initial platform telemetry metrics."""
    return [
        PlatformMetric(
            label="Repositories Indexed",
            value="128",
            delta="+14% this week",
            icon="folder-git-2",
        ),
        PlatformMetric(
            label="Avg PR Cycle Time",
            value="4.2h",
            delta="-18% faster",
            icon="clock",
        ),
        PlatformMetric(
            label="Deployment Frequency",
            value="24 / wk",
            delta="Elite tier",
            icon="rocket",
        ),
        PlatformMetric(
            label="Code Health Score",
            value="96.4%",
            delta="+2.1 pts",
            icon="shield-check",
        ),
    ]
