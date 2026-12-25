from datetime import datetime, timezone
import json
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.architecture import ArchitectureReport
from app.models.indexed_file import IndexedFile
from app.models.workspace import Workspace
from app.repositories.file_index_repository import FileIndexRepository


def _detect_pattern(dirs: set[str], filenames: set[str]) -> tuple[str, float, list[str]]:
    """Infer software architecture pattern from directory and file structure."""
    tokens = {part.lower() for d in dirs for part in d.split("/") if part}
    detected_layers: list[str] = []

    layer_map = {
        "Presentation / Routes": {"routes", "routers", "controllers", "api", "views"},
        "Business Logic / Services": {"services", "use_cases", "application"},
        "Data Access / Repositories": {"repositories", "dal", "dao"},
        "Domain / Models": {"models", "entities", "domain"},
        "Schemas / DTOs": {"schemas", "dto"},
        "Configuration / Core": {"core", "config", "settings"},
        "UI / Templates": {"templates", "static", "components", "pages"},
    }
    for label, keys in layer_map.items():
        if tokens & keys:
            detected_layers.append(label)

    lower_files = {f.lower() for f in filenames}
    if {"domain", "adapters"} <= tokens or {"ports", "adapters"} <= tokens:
        return "Hexagonal Architecture", 90.0, detected_layers
    if (tokens & {"routes", "routers", "api"}) and ("services" in tokens) and ("repositories" in tokens) and ("models" in tokens):
        return "Clean / Layered Architecture", 95.0, detected_layers
    if ("models" in tokens) and (tokens & {"views", "templates"}) and (tokens & {"controllers", "routes"}):
        return "MVC Architecture", 88.0, detected_layers
    if "services" in tokens and len([f for f in filenames if f.lower() == "dockerfile"]) > 1:
        return "Microservices Architecture", 82.0, detected_layers
    if "package.json" in lower_files and (tokens & {"src", "components", "pages", "app"}):
        return "Frontend SPA / Component Architecture", 84.0, detected_layers or ["Frontend Components", "Static Assets"]
    if "index.html" in lower_files and len(detected_layers) <= 1:
        return "Static Web / Portfolio Architecture", 85.0, detected_layers or ["HTML Pages", "Stylesheets & Scripts", "Static Assets"]
    if len(detected_layers) >= 2:
        return "Modular Monolith", 78.0, detected_layers
    return "Standard Monolith / Flat Project", 70.0, detected_layers or ["Application Root"]


def _find_circular_dependencies(edges: dict[str, set[str]]) -> list[list[str]]:
    """Detect simple cycles in internal module dependency graph."""
    cycles: list[list[str]] = []
    visited: set[str] = set()
    stack: list[str] = []
    on_stack: set[str] = set()

    def dfs(node: str) -> None:
        visited.add(node)
        stack.append(node)
        on_stack.add(node)
        for nxt in edges.get(node, set()):
            if nxt not in visited:
                dfs(nxt)
            elif nxt in on_stack:
                idx = stack.index(nxt)
                cycle = stack[idx:] + [nxt]
                if cycle not in cycles and len(cycles) < 15:
                    cycles.append(cycle)
        stack.pop()
        on_stack.remove(node)

    for n in list(edges.keys()):
        if n not in visited:
            dfs(n)
    return cycles


def _sanitize_mermaid_id(name: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in name)


class ArchitectureService:
    """Discovers software architecture, module dependencies, and Mermaid diagrams."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.index_repo = FileIndexRepository(db)

    def discover(self, workspace: Workspace) -> ArchitectureReport:
        files: list[IndexedFile] = self.index_repo.list_for_workspace(workspace.id, limit=2000)
        dirs = {f.parent_dir for f in files if f.parent_dir}
        filenames = {f.name for f in files}

        pattern, confidence, layers = _detect_pattern(dirs, filenames)

        # First pass: collect all top-level components
        module_edges: dict[str, set[str]] = {}
        components: dict[str, int] = {}
        for f in files:
            comp = f.parent_dir.split("/")[0] if f.parent_dir else "root"
            components[comp] = components.get(comp, 0) + 1
            module_edges.setdefault(comp, set())

        # Second pass: build internal module dependency edges
        for f in files:
            comp = f.parent_dir.split("/")[0] if f.parent_dir else "root"
            try:
                imports = json.loads(f.imports_json)
            except Exception:
                imports = []

            for imp in imports:
                parts = imp.replace("/", ".").split(".")
                for p in parts:
                    if p in components and p != comp:
                        module_edges[comp].add(p)

        circular_deps = _find_circular_dependencies(module_edges)

        # Build Mermaid.js flowchart
        mermaid_lines = ["flowchart LR"]
        for comp, cnt in sorted(components.items())[:20]:
            cid = _sanitize_mermaid_id(comp)
            mermaid_lines.append(f'  {cid}["{comp} ({cnt})"]')
        for src, targets in sorted(module_edges.items()):
            sid = _sanitize_mermaid_id(src)
            for tgt in sorted(targets):
                tid = _sanitize_mermaid_id(tgt)
                mermaid_lines.append(f"  {sid} --> {tid}")

        if len(mermaid_lines) == 1:
            mermaid_lines.append('  root["Application Root"]')

        dep_list = [
            {"source": src, "target": tgt}
            for src, targets in sorted(module_edges.items())
            for tgt in sorted(targets)
        ]
        comp_list = [
            {"name": name, "file_count": cnt}
            for name, cnt in sorted(components.items(), key=lambda x: -x[1])
        ]

        report = self.db.scalar(
            select(ArchitectureReport).where(ArchitectureReport.workspace_id == workspace.id)
        )
        if not report:
            report = ArchitectureReport(workspace_id=workspace.id)

        report.detected_pattern = pattern
        report.confidence_score = confidence
        report.layers_json = json.dumps(layers)
        report.components_json = json.dumps(comp_list)
        report.dependencies_json = json.dumps(dep_list)
        report.circular_deps_json = json.dumps(circular_deps)
        report.mermaid_diagram = "\n".join(mermaid_lines)
        report.discovered_at = datetime.now(timezone.utc)

        self.db.add(report)
        self.db.commit()
        self.db.refresh(report)
        return report
