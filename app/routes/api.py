import asyncio
import hashlib
import hmac
import json
import os
from fastapi import APIRouter, Depends, Form, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.dependencies import require_authenticated_user
from app.core.security import create_share_token
from app.db.session import get_db
from app.models.repository import Repository
from app.models.user import User
from app.models.workspace import Workspace
from app.schemas.health import HealthResponse
from app.services.copilot_service import CopilotService
from app.services.guide_assistant_service import GuideAssistantService
from app.services.health_score_service import HealthScoreService
from app.services.platform_service import get_hero_metrics
from app.services.scanner_service import ScannerService
from app.services.workspace_service import WorkspaceService
from app.utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api/v1", tags=["api"])
templates = Jinja2Templates(directory="app/templates")


@router.get("/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    """Verify application and database connectivity."""
    settings = get_settings()
    db_status = "connected"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "unavailable"

    return HealthResponse(
        status="ok",
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.ENVIRONMENT,
        database=db_status,
    )


@router.get("/partials/hero-stats", response_class=HTMLResponse)
def hero_stats_partial(request: Request) -> HTMLResponse:
    """Return HTMX partial for live platform telemetry cards."""
    metrics = get_hero_metrics()
    return templates.TemplateResponse(
        request=request,
        name="partials/hero_stats.html",
        context={"metrics": metrics},
    )


@router.post("/webhooks/github")
async def github_webhook_rescan(
    request: Request,
    x_hub_signature_256: str | None = Header(default=None),
    x_github_event: str = Header(default="push"),
    db: Session = Depends(get_db),
):
    """GitHub Push Webhook: verify optional HMAC signature and auto-rescan matching workspaces."""
    raw_body = await request.body()
    secret = os.getenv("GITHUB_WEBHOOK_SECRET", "").strip()
    if secret:
        expected = "sha256=" + hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        if not x_hub_signature_256 or not hmac.compare_digest(expected, x_hub_signature_256):
            raise HTTPException(status_code=403, detail="Invalid webhook signature.")

    try:
        payload = json.loads(raw_body.decode("utf-8") or "{}")
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid JSON payload.")

    repo_full_name = (payload.get("repository") or {}).get("full_name", "")
    if x_github_event == "ping":
        return JSONResponse({"status": "pong", "repository": repo_full_name})

    if not repo_full_name:
        return JSONResponse({"status": "ignored", "reason": "No repository.full_name in payload."})

    repos = list(db.scalars(select(Repository).where(Repository.full_name == repo_full_name)).all())
    rescanned = 0
    for repo in repos:
        ws = db.scalar(select(Workspace).where(Workspace.repository_id == repo.id))
        if not ws:
            continue
        try:
            WorkspaceService(db).sync_workspace(ws)
        except Exception as exc:
            logger.warning("Webhook git sync skipped for %s: %s", repo_full_name, exc)
        try:
            ScannerService(db).scan_workspace(ws)
            HealthScoreService(db).compute_snapshot(ws)
            rescanned += 1
        except Exception as exc:
            logger.warning("Webhook rescan failed for %s: %s", repo_full_name, exc)

    return JSONResponse(
        {
            "status": "ok",
            "event": x_github_event,
            "repository": repo_full_name,
            "workspaces_rescanned": rescanned,
        }
    )


@router.get("/workspaces/{workspace_id}/share-link")
def generate_public_share_link(
    workspace_id: int,
    request: Request,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Generate a signed 30-day read-only public report URL for a workspace."""
    ws = db.get(Workspace, workspace_id)
    if not ws or ws.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    token = create_share_token(ws.id)
    base_url = str(request.base_url).rstrip("/")
    return JSONResponse({"share_url": f"{base_url}/share/{token}", "token": token})


@router.post("/workspaces/{workspace_id}/copilot/stream")
async def copilot_stream_sse(
    workspace_id: int,
    question: str = Form(...),
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Stream AI Engineering Copilot response token-by-token via Server-Sent Events (SSE)."""
    ws = db.get(Workspace, workspace_id)
    if not ws or ws.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Workspace not found.")

    session_obj = CopilotService(db).ask(ws, current_user.id, question.strip())
    answer = session_obj.answer_markdown or ""

    async def event_generator():
        words = answer.split(" ")
        for idx, word in enumerate(words):
            chunk = word + (" " if idx < len(words) - 1 else "")
            yield f"data: {json.dumps({'token': chunk})}\n\n"
            await asyncio.sleep(0.015)
        yield f"data: {json.dumps({'done': True, 'session_id': session_obj.id})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.get("/badge/{workspace_id}.svg")
def workspace_score_badge_svg(workspace_id: int, db: Session = Depends(get_db)):
    """Return a live embeddable SVG Engineering Score badge for GitHub READMEs."""
    from fastapi.responses import Response

    hist = HealthScoreService(db).list_history(workspace_id)
    if hist:
        score = hist[0].overall_score
        label = f"{score}/100"
        color = "#10b981" if score >= 80 else "#38bdf8" if score >= 60 else "#f59e0b"
    else:
        label = "unscored"
        color = "#64748b"

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="196" height="20" role="img" aria-label="Aethermind Score: {label}">
  <linearGradient id="s" x2="0" y2="100%">
    <stop offset="0" stop-color="#bbb" stop-opacity=".1"/>
    <stop offset="1" stop-opacity=".1"/>
  </linearGradient>
  <clipPath id="r"><rect width="196" height="20" rx="3" fill="#fff"/></clipPath>
  <g clip-path="url(#r)">
    <rect width="122" height="20" fill="#0f172a"/>
    <rect x="122" width="74" height="20" fill="{color}"/>
    <rect width="196" height="20" fill="url(#s)"/>
  </g>
  <g fill="#fff" text-anchor="middle" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" font-size="11">
    <text x="61" y="14">Aethermind Score</text>
    <text x="159" y="14" font-weight="bold">{label}</text>
  </g>
</svg>"""
    return Response(content=svg, media_type="image/svg+xml", headers={"Cache-Control": "no-cache"})


@router.post("/guide/ask")
async def ask_offline_guide(request: Request):
    """100% Offline, API-key-less AETHER-BOT Guide Assistant endpoint (publicly accessible)."""
    try:
        body = await request.json()
        question = str(body.get("question", "")).strip()
    except Exception:
        question = ""
    return JSONResponse(GuideAssistantService.ask(question))
