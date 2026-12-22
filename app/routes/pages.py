from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.core.config import get_settings
from app.services.platform_service import get_hero_metrics, get_platform_features

router = APIRouter(tags=["pages"])
templates = Jinja2Templates(directory="app/templates")


def _base_context(request: Request, active_page: str, page_title: str) -> dict:
    """Build shared template context for all pages."""
    settings = get_settings()
    return {
        "request": request,
        "app_name": settings.APP_NAME,
        "app_version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "active_page": active_page,
        "page_title": page_title,
    }


@router.get("/", response_class=HTMLResponse)
def landing_page(request: Request) -> HTMLResponse:
    """Render the primary Aethermind Forge landing page."""
    ctx = _base_context(request, active_page="home", page_title="GitHub Engineering Intelligence")
    ctx["features"] = get_platform_features()
    ctx["metrics"] = get_hero_metrics()
    return templates.TemplateResponse(request=request, name="pages/index.html", context=ctx)


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(request: Request) -> HTMLResponse:
    """Render the engineering intelligence dashboard."""
    ctx = _base_context(request, active_page="dashboard", page_title="Command Dashboard")
    ctx["metrics"] = get_hero_metrics()
    return templates.TemplateResponse(request=request, name="pages/dashboard.html", context=ctx)


@router.get("/repositories", response_class=HTMLResponse)
def repositories_page(request: Request) -> HTMLResponse:
    """Render the tracked repositories overview."""
    ctx = _base_context(request, active_page="repositories", page_title="Repositories")
    return templates.TemplateResponse(request=request, name="pages/repositories.html", context=ctx)


@router.get("/analytics", response_class=HTMLResponse)
def analytics_page(request: Request) -> HTMLResponse:
    """Render the DORA and engineering analytics view."""
    ctx = _base_context(request, active_page="analytics", page_title="Analytics")
    return templates.TemplateResponse(request=request, name="pages/analytics.html", context=ctx)


@router.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request) -> HTMLResponse:
    """Render platform configuration and environment status."""
    ctx = _base_context(request, active_page="settings", page_title="Settings")
    return templates.TemplateResponse(request=request, name="pages/settings.html", context=ctx)
