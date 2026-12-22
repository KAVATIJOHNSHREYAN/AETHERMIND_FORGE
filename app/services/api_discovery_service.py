import ast
import json
from pathlib import Path
import re
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.api_discovery import APIDiscoveryReport, DiscoveredEndpoint
from app.models.workspace import Workspace
from app.repositories.file_index_repository import FileIndexRepository

HTTP_METHODS = {"get", "post", "put", "delete", "patch"}
PATH_PARAM_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")
EXPRESS_ROUTE_RE = re.compile(r"""(?:app|router)\.(get|post|put|delete|patch)\(\s*['"]([^'"]+)['"]""", re.IGNORECASE)
GRAPHQL_RE = re.compile(r"""(?:type\s+Query|GraphQLRouter|graphql_sync)""")


class APIDiscoveryService:
    """Static API discovery and safe endpoint testing service."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.index_repo = FileIndexRepository(db)

    def discover(self, workspace: Workspace) -> APIDiscoveryReport:
        files = self.index_repo.list_for_workspace(workspace.id, limit=2000)
        root = Path(workspace.local_path)
        endpoints: list[DiscoveredEndpoint] = []

        for idx_file in files:
            full_path = root / idx_file.relative_path
            if not full_path.exists():
                continue
            try:
                source = full_path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue

            if idx_file.language == "Python":
                endpoints.extend(self._scan_python(source, idx_file.relative_path))
            elif idx_file.language in {"JavaScript", "TypeScript"}:
                endpoints.extend(self._scan_js(source, idx_file.relative_path))

            if GRAPHQL_RE.search(source):
                endpoints.append(
                    DiscoveredEndpoint(
                        protocol="GraphQL",
                        method="GRAPHQL",
                        path="/graphql",
                        handler_name="graphql_endpoint",
                        file_path=idx_file.relative_path,
                        category="GraphQL",
                        auth_required=False,
                        params_json="[]",
                        description="GraphQL endpoint/schema detected.",
                    )
                )

        rest_count = sum(1 for e in endpoints if e.protocol == "REST")
        ws_count = sum(1 for e in endpoints if e.protocol == "WebSocket")
        gql_count = sum(1 for e in endpoints if e.protocol == "GraphQL")

        report = APIDiscoveryReport(
            workspace_id=workspace.id,
            total_endpoints=len(endpoints),
            rest_count=rest_count,
            ws_count=ws_count,
            graphql_count=gql_count,
        )
        self.db.add(report)
        self.db.commit()
        self.db.refresh(report)

        for ep in endpoints:
            ep.report_id = report.id
        if endpoints:
            self.db.add_all(endpoints)
            self.db.commit()

        return report

    def _scan_python(self, source: str, rel_path: str) -> list[DiscoveredEndpoint]:
        found: list[DiscoveredEndpoint] = []
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return found

        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for dec in node.decorator_list:
                if not isinstance(dec, ast.Call) or not isinstance(dec.func, ast.Attribute):
                    continue
                attr = dec.func.attr.lower()
                if attr not in HTTP_METHODS and attr != "websocket":
                    continue

                route_path = "/"
                if dec.args and isinstance(dec.args[0], ast.Constant) and isinstance(dec.args[0].value, str):
                    route_path = dec.args[0].value

                protocol = "WebSocket" if attr == "websocket" else "REST"
                method = "WS" if attr == "websocket" else attr.upper()
                params = PATH_PARAM_RE.findall(route_path)
                arg_names = [a.arg for a in node.args.args]
                auth_req = any("user" in a.lower() or "auth" in a.lower() for a in arg_names)

                resp_model = None
                for kw in dec.keywords:
                    if kw.arg == "response_model" and isinstance(kw.value, ast.Name):
                        resp_model = kw.value.id

                category = rel_path.split("/")[0].title() if "/" in rel_path else "General"
                found.append(
                    DiscoveredEndpoint(
                        protocol=protocol,
                        method=method,
                        path=route_path,
                        handler_name=node.name,
                        file_path=rel_path,
                        category=category,
                        auth_required=auth_req,
                        params_json=json.dumps(params),
                        response_schema=resp_model,
                        description=ast.get_docstring(node),
                    )
                )
        return found

    def _scan_js(self, source: str, rel_path: str) -> list[DiscoveredEndpoint]:
        found: list[DiscoveredEndpoint] = []
        for match in EXPRESS_ROUTE_RE.finditer(source):
            method = match.group(1).upper()
            path = match.group(2)
            found.append(
                DiscoveredEndpoint(
                    protocol="REST",
                    method=method,
                    path=path,
                    handler_name="express_handler",
                    file_path=rel_path,
                    category="Express/Node",
                    auth_required=False,
                    params_json=json.dumps(PATH_PARAM_RE.findall(path)),
                )
            )
        return found

    def get_latest_report(self, workspace_id: int) -> APIDiscoveryReport | None:
        stmt = (
            select(APIDiscoveryReport)
            .where(APIDiscoveryReport.workspace_id == workspace_id)
            .order_by(APIDiscoveryReport.discovered_at.desc())
        )
        return self.db.scalar(stmt)

    def list_endpoints(self, report_id: int, method: str = "", search: str = "") -> list[DiscoveredEndpoint]:
        stmt = select(DiscoveredEndpoint).where(DiscoveredEndpoint.report_id == report_id)
        if method:
            stmt = stmt.where(DiscoveredEndpoint.method == method.upper())
        if search.strip():
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                DiscoveredEndpoint.path.ilike(term)
                | DiscoveredEndpoint.handler_name.ilike(term)
                | DiscoveredEndpoint.file_path.ilike(term)
            )
        return list(self.db.scalars(stmt.order_by(DiscoveredEndpoint.path.asc())).all())

    def test_endpoint_safely(self, base_url: str, method: str, path: str) -> dict:
        """Execute a safe HTTP test request against an authorized/local deployment."""
        clean_base = base_url.rstrip("/")
        if not (clean_base.startswith("http://localhost") or clean_base.startswith("http://127.0.0.1") or clean_base.startswith("https://")):
            return {"status_code": 400, "error": "Only localhost or HTTPS targets are permitted."}

        url = f"{clean_base}{path}"
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.request(method=method.upper(), url=url)
            return {
                "status_code": resp.status_code,
                "body": resp.text[:1500],
            }
        except httpx.HTTPError as exc:
            return {"status_code": 502, "error": f"Request failed: {exc}"}
