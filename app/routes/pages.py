from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.core.config import get_settings
from app.core.dependencies import get_current_user_optional, require_authenticated_user
from app.models.user import User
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
) -> HTMLResponse:
    """Render the engineering intelligence dashboard (protected)."""
    ctx = _base_context(
        request,
        active_page="dashboard",
        page_title="Command Dashboard",
        current_user=current_user,
    )
    ctx["metrics"] = get_hero_metrics()
    return templates.TemplateResponse(request=request, name="pages/dashboard.html", context=ctx)


@router.get("/repositories", response_class=HTMLResponse)
def repositories_page(
    request: Request,
    current_user: User = Depends(require_authenticated_user),
) -> HTMLResponse:
    """Render the tracked repositories overview (protected)."""
    ctx = _base_context(
        request,
        active_page="repositories",
        page_title="Repositories",
        current_user=current_user,
    )
    return templates.TemplateResponse(request=request, name="pages/repositories.html", context=ctx)


@router.get("/analytics", response_class=HTMLResponse)
def analytics_page(
    request: Request,
    current_user: User = Depends(require_authenticated_user),
) -> HTMLResponse:
    """Render the DORA and engineering analytics view (protected)."""
    ctx = _base_context(
        request,
        active_page="analytics",
        page_title="Analytics",
        current_user=current_user,
    )
    return templates.TemplateResponse(request=request, name="pages/analytics.html", context=ctx)


@router.get("/settings", response_class=HTMLResponse)
def settings_page(
    request: Request,
    current_user: User = Depends(require_authenticated_user),
) -> HTMLResponse:
    """Render platform configuration and environment status (protected)."""
    ctx = _base_context(
        request,
        active_page="settings",
        page_title="Settings",
        current_user=current_user,
    )
    return templates.TemplateResponse(request=request, name="pages/settings.html", context=ctx)
