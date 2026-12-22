from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.schemas.health import HealthResponse
from app.services.platform_service import get_hero_metrics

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
