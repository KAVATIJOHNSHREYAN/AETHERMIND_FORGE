import math
import httpx
from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.dependencies import get_current_user_optional, require_authenticated_user
from app.db.session import get_db
from app.models.user import User
from app.repositories.repository_repository import RepositoryRepository
from app.services.github_service import GitHubAPIError, GitHubService
from app.services.health_score_service import HealthScoreService
from app.services.platform_service import get_hero_metrics, get_platform_features

router = APIRouter(tags=["pages"])
templates = Jinja2Templates(directory="app/templates")


def _base_context(
    request: Request,
    active_page: str,
    page_title: str,
    current_user: User | None = None,
) -> dict:
    """Build shared template context for all pages."""
    settings = get_settings()
    return {
        "request": request,
        "app_name": settings.APP_NAME,
        "app_version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "active_page": active_page,
        "page_title": page_title,
        "current_user": current_user,
    }


@router.get("/", response_class=HTMLResponse)
def landing_page(
    request: Request,
    current_user: User | None = Depends(get_current_user_optional),
) -> HTMLResponse:
    """Render the primary Aethermind Forge landing page."""
    ctx = _base_context(
        request,
        active_page="home",
        page_title="GitHub Engineering Intelligence",
        current_user=current_user,
    )
    ctx["features"] = get_platform_features()
    ctx["metrics"] = get_hero_metrics()
    return templates.TemplateResponse(request=request, name="pages/index.html", context=ctx)


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(
    request: Request,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> HTMLResponse:
    """Render the live executive Command Dashboard with real user metrics and controls."""
    from sqlalchemy import func, select
    from app.models.health_snapshot import EngineeringHealthSnapshot
    from app.models.indexed_file import IndexedFile
    from app.models.repository import Repository
    from app.models.workspace import Workspace
    from app.services.health_score_service import HealthScoreService

    settings = get_settings()
    repo_count = db.scalar(
        select(func.count(Repository.id)).where(Repository.user_id == current_user.id)
    ) or 0
    ws_rows = db.execute(
        select(Workspace, Repository)
        .join(Repository, Workspace.repository_id == Repository.id)
        .where(Workspace.user_id == current_user.id)
        .order_by(Workspace.updated_at.desc())
        .limit(6)
    ).all()
    workspace_count = db.scalar(
        select(func.count(Workspace.id)).where(Workspace.user_id == current_user.id)
    ) or 0
    files_indexed = db.scalar(
        select(func.count(IndexedFile.id))
        .join(Workspace, IndexedFile.workspace_id == Workspace.id)
        .where(Workspace.user_id == current_user.id)
    ) or 0

    health_svc = HealthScoreService(db)
    workspace_cards = []
    scores = []
    for ws, repo in ws_rows:
        hist = health_svc.list_history(ws.id)
        latest = hist[0] if hist else None
        if latest:
            scores.append(latest.overall_score)
        workspace_cards.append({"ws": ws, "repo": repo, "snapshot": latest})

    avg_score = round(sum(scores) / len(scores), 1) if scores else None
    db_engine = "PostgreSQL" if settings.DATABASE_URL.startswith(("postgres://", "postgresql://")) else "SQLite"

    ctx = _base_context(
        request,
        active_page="dashboard",
        page_title="Command Dashboard",
        current_user=current_user,
    )
    ctx.update(
        {
            "repo_count": repo_count,
            "workspace_count": workspace_count,
            "files_indexed": files_indexed,
            "avg_score": avg_score,
            "workspace_cards": workspace_cards,
            "db_engine": db_engine,
            "github_connected": bool(current_user.github_username),
        }
    )
    return templates.TemplateResponse(request=request, name="pages/dashboard.html", context=ctx)


@router.get("/repositories", response_class=HTMLResponse)
def repositories_page(
    request: Request,
    q: str = "",
    page: int = 1,
    success: str | None = None,
    error: str | None = None,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> HTMLResponse:
    """Render the tracked repositories overview with search & pagination (protected)."""
    per_page = 9
    repos, total = RepositoryRepository(db).list_for_user(
        current_user.id, search=q, page=page, per_page=per_page
    )
    total_pages = max(1, math.ceil(total / per_page))

    ctx = _base_context(
        request,
        active_page="repositories",
        page_title="Repositories",
        current_user=current_user,
    )
    ctx.update(
        {
            "repos": repos,
            "total_repos": total,
            "page": max(1, min(page, total_pages)),
            "total_pages": total_pages,
            "search": q,
            "github_connected": bool(current_user.github_token_encrypted),
            "success": success,
            "error": error,
        }
    )
    return templates.TemplateResponse(request=request, name="pages/repositories.html", context=ctx)


@router.post("/repositories/sync")
def sync_repositories(
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Trigger manual GitHub repository synchronization."""
    try:
        synced = GitHubService(db).sync_user_repositories(current_user)
    except GitHubAPIError as exc:
        return RedirectResponse(
            url=f"/repositories?error={str(exc)}",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    return RedirectResponse(
        url=f"/repositories?success=Synced {synced} repositories from GitHub.",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/repositories/import-public")
def import_public_repository(
    repo_slug: str = Form(...),
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Import any public GitHub repository by owner/repo or URL without OAuth."""
    cleaned = repo_slug.strip().rstrip("/").replace("https://github.com/", "").replace(".git", "")
    if "/" not in cleaned or len(cleaned.split("/")) != 2:
        return RedirectResponse(
            url="/repositories?error=Enter a valid GitHub repository like owner/repo.",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(
                f"https://api.github.com/repos/{cleaned}",
                headers={"Accept": "application/vnd.github+json"},
            )
        if resp.status_code != 200:
            return RedirectResponse(
                url=f"/repositories?error=Could not fetch '{cleaned}' from GitHub (HTTP {resp.status_code}).",
                status_code=status.HTTP_303_SEE_OTHER,
            )
        RepositoryRepository(db).upsert_from_github(current_user.id, resp.json())
    except httpx.HTTPError as exc:
        return RedirectResponse(
            url=f"/repositories?error=Network error contacting GitHub: {exc}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    return RedirectResponse(
        url=f"/repositories?success=Imported {cleaned} from GitHub.",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/analytics", response_class=HTMLResponse)
def analytics_page(
    request: Request,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> HTMLResponse:
    """Render side-by-side repository engineering health comparison (protected)."""
    ctx = _base_context(
        request,
        active_page="analytics",
        page_title="Analytics & Comparison",
        current_user=current_user,
    )
    ctx["comparisons"] = HealthScoreService(db).compare_user_workspaces(current_user.id)
    return templates.TemplateResponse(request=request, name="pages/analytics.html", context=ctx)


@router.get("/settings", response_class=HTMLResponse)
def settings_page(
    request: Request,
    current_user: User = Depends(require_authenticated_user),
) -> HTMLResponse:
    """Render platform configuration, account preferences, webhook setup, and diagnostics (protected)."""
    settings = get_settings()
    db_engine = "PostgreSQL" if settings.DATABASE_URL.startswith(("postgres://", "postgresql://")) else "SQLite"
    base_url = str(request.base_url).rstrip("/")
    ctx = _base_context(
        request,
        active_page="settings",
        page_title="Settings",
        current_user=current_user,
    )
    ctx.update(
        {
            "db_engine": db_engine,
            "cookie_secure": settings.COOKIE_SECURE,
            "github_oauth_configured": bool(settings.GITHUB_CLIENT_ID and settings.GITHUB_CLIENT_SECRET),
            "webhook_url": f"{base_url}/api/v1/webhooks/github",
            "token_expire_minutes": settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        }
    )
    return templates.TemplateResponse(request=request, name="pages/settings.html", context=ctx)


@router.get("/faq", response_class=HTMLResponse)
def faq_page(
    request: Request,
    current_user: User | None = Depends(get_current_user_optional),
) -> HTMLResponse:
    """Render the searchable FAQ & Offline 3D AETHER-BOT Verification Center."""
    from app.services.guide_assistant_service import GuideAssistantService

    ctx = _base_context(
        request,
        active_page="faq",
        page_title="FAQ & Guide",
        current_user=current_user,
    )
    ctx["faqs"] = GuideAssistantService.list_faqs()
    return templates.TemplateResponse(request=request, name="pages/faq.html", context=ctx)


@router.get("/repositories/{repo_id}", response_class=HTMLResponse)
def repository_workspace_page(
    request: Request,
    repo_id: int,
    error: str | None = None,
    success: str | None = None,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Render the central internal Repository Engineering Workspace."""
    from sqlalchemy import select
    from app.models.repository import Repository
    from app.repositories.workspace_repository import WorkspaceRepository

    repo = db.scalar(
        select(Repository).where(
            Repository.id == repo_id,
            Repository.user_id == current_user.id,
        )
    )
    if not repo:
        return RedirectResponse(
            url="/repositories?error=Repository not found.",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    ws = WorkspaceRepository(db).get_by_user_and_repo(current_user.id, repo.id)
    needs_init = not (ws and ws.status == "ready")

    lang_stats = []
    total_files = 0
    total_lines = 0
    analysis_report = None
    arch_report = None
    sec_report = None
    health_snapshot = None
    readme_preview = None

    if not needs_init and ws:
        from pathlib import Path
        from app.models.architecture import ArchitectureReport
        from app.repositories.analysis_repository import AnalysisRepository
        from app.repositories.file_index_repository import FileIndexRepository
        from app.services.health_score_service import HealthScoreService
        from app.services.security_intel_service import SecurityIntelService

        lang_stats = FileIndexRepository(db).get_language_distribution(ws.id)
        total_files = sum(row[1] for row in lang_stats)
        total_lines = sum(row[2] for row in lang_stats)
        analysis_report = AnalysisRepository(db).get_report_by_workspace(ws.id)
        arch_report = db.scalar(
            select(ArchitectureReport).where(ArchitectureReport.workspace_id == ws.id)
        )
        sec_hist = SecurityIntelService(db).list_history(ws.id)
        sec_report = sec_hist[0] if sec_hist else None
        health_hist = HealthScoreService(db).list_history(ws.id)
        health_snapshot = health_hist[0] if health_hist else None

        for candidate in ("README.md", "readme.md", "Readme.md"):
            readme_path = Path(ws.local_path) / candidate
            if readme_path.exists():
                try:
                    readme_preview = readme_path.read_text(encoding="utf-8", errors="ignore")[:3000]
                except OSError:
                    pass
                break

    ctx = _base_context(
        request,
        active_page="repositories",
        page_title=f"{repo.name} — Workspace",
        current_user=current_user,
    )
    ctx.update(
        {
            "repo": repo,
            "workspace": ws,
            "needs_init": needs_init,
            "lang_stats": lang_stats,
            "total_files": total_files,
            "total_lines": total_lines,
            "analysis_report": analysis_report,
            "arch_report": arch_report,
            "sec_report": sec_report,
            "health_snapshot": health_snapshot,
            "readme_preview": readme_preview,
            "error": error,
            "success": success,
        }
    )
    return templates.TemplateResponse(request=request, name="pages/repository_workspace.html", context=ctx)


@router.post("/repositories/{repo_id}/run-all")
def run_full_intelligence_suite(
    repo_id: int,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Run Static Analysis, Architecture Discovery, Security Scan, and Health Score in one click."""
    from urllib.parse import quote
    from sqlalchemy import select
    from app.models.repository import Repository
    from app.repositories.workspace_repository import WorkspaceRepository
    from app.services.architecture_service import ArchitectureService
    from app.services.health_score_service import HealthScoreService
    from app.services.scanner_service import ScannerService
    from app.services.security_intel_service import SecurityIntelService
    from app.services.static_analysis_service import StaticAnalysisService
    from app.utils.logger import get_logger

    logger = get_logger(__name__)
    repo = db.scalar(
        select(Repository).where(
            Repository.id == repo_id,
            Repository.user_id == current_user.id,
        )
    )
    if not repo:
        return RedirectResponse(url="/repositories?error=Repository not found.", status_code=status.HTTP_303_SEE_OTHER)

    ws = WorkspaceRepository(db).get_by_user_and_repo(current_user.id, repo.id)
    if not ws or ws.status != "ready":
        return RedirectResponse(url=f"/repositories/{repo_id}?error=Please initialize the workspace first.", status_code=status.HTTP_303_SEE_OTHER)

    try:
        ScannerService(db).scan_workspace(ws)
        StaticAnalysisService(db).analyze_workspace(ws)
        ArchitectureService(db).discover(ws)
        SecurityIntelService(db).scan_workspace(ws)
        snap = HealthScoreService(db).compute_snapshot(ws)
    except Exception as exc:
        db.rollback()
        logger.exception("Full intelligence suite failed for repo %s", repo_id)
        return RedirectResponse(
            url=f"/repositories/{repo_id}?error={quote(f'Analysis failed: {exc}')}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    return RedirectResponse(
        url=f"/repositories/{repo_id}?success={quote(f'Full intelligence suite complete! Engineering Health Score: {snap.overall_score}/100.')}",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/repositories/{repo_id}/initialize")
def initialize_repository_workspace(
    repo_id: int,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Clone and index a repository into its internal engineering workspace."""
    from sqlalchemy import select
    from app.models.repository import Repository
    from app.services.scanner_service import ScannerService
    from app.services.workspace_service import WorkspaceError, WorkspaceService

    repo = db.scalar(
        select(Repository).where(
            Repository.id == repo_id,
            Repository.user_id == current_user.id,
        )
    )
    if not repo:
        return RedirectResponse(
            url="/repositories?error=Repository not found.",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    from urllib.parse import quote
    from app.utils.logger import get_logger
    logger = get_logger(__name__)
    try:
        ws = WorkspaceService(db).clone_or_sync(current_user, repo)
        ScannerService(db).scan_workspace(ws)
    except WorkspaceError as exc:
        db.rollback()
        logger.warning("Workspace init failed for repo %s: %s", repo_id, exc)
        return RedirectResponse(
            url=f"/repositories/{repo_id}?error={quote(str(exc))}",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except Exception as exc:
        db.rollback()
        logger.exception("Unexpected error initializing workspace for repo %s", repo_id)
        return RedirectResponse(
            url=f"/repositories/{repo_id}?error={quote(f'Initialization failed: {exc}')}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    return RedirectResponse(
        url=f"/repositories/{repo_id}?success=Workspace initialized and indexed.",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/share/{token}", response_class=HTMLResponse)
def public_shared_report(
    token: str,
    request: Request,
    db: Session = Depends(get_db),
):
    """Render a read-only public engineering health & architecture report from a signed share token."""
    import json
    from sqlalchemy import select
    from app.core.security import decode_share_token
    from app.models.architecture import ArchitectureReport
    from app.models.repository import Repository
    from app.models.workspace import Workspace
    from app.services.health_score_service import HealthScoreService

    workspace_id = decode_share_token(token)
    if not workspace_id:
        ctx = _base_context(request, active_page="home", page_title="Invalid Share Link")
        ctx["invalid"] = True
        return templates.TemplateResponse(
            request=request,
            name="pages/public_report.html",
            context=ctx,
            status_code=status.HTTP_404_NOT_FOUND,
        )

    ws = db.get(Workspace, workspace_id)
    if not ws:
        ctx = _base_context(request, active_page="home", page_title="Report Not Found")
        ctx["invalid"] = True
        return templates.TemplateResponse(
            request=request,
            name="pages/public_report.html",
            context=ctx,
            status_code=status.HTTP_404_NOT_FOUND,
        )

    repo = db.get(Repository, ws.repository_id)
    hist = HealthScoreService(db).list_history(ws.id)
    snapshot = hist[0] if hist else None
    arch = db.scalar(select(ArchitectureReport).where(ArchitectureReport.workspace_id == ws.id))

    explanations = json.loads(snapshot.explanations_json) if snapshot and snapshot.explanations_json else {}
    recommendations = json.loads(snapshot.recommendations_json) if snapshot and snapshot.recommendations_json else []

    ctx = _base_context(
        request,
        active_page="home",
        page_title=f"Engineering Report — {repo.full_name if repo else ws.id}",
    )
    ctx.update(
        {
            "invalid": False,
            "workspace": ws,
            "repo": repo,
            "snapshot": snapshot,
            "arch": arch,
            "explanations": explanations,
            "recommendations": recommendations,
        }
    )
    return templates.TemplateResponse(request=request, name="pages/public_report.html", context=ctx)
