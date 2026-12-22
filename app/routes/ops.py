from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.dependencies import require_authenticated_user
from app.db.session import get_db
from app.models.user import User
from app.services.collaboration_service import CollaborationService
from app.services.job_queue_service import JobQueueService
from app.services.ops_service import OpsService

router = APIRouter(tags=["enterprise"])
templates = Jinja2Templates(directory="app/templates")


@router.get("/teams", response_class=HTMLResponse)
def teams_page(
    request: Request,
    success: str | None = None,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    collab = CollaborationService(db)
    return templates.TemplateResponse(
        request=request,
        name="pages/teams.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "teams",
            "page_title": "Team Workspace",
            "current_user": current_user,
            "orgs": collab.list_user_organizations(current_user.id),
            "activity": collab.list_activity(current_user.id),
            "notifications": collab.list_notifications(current_user.id),
            "success": success,
        },
    )


@router.post("/teams/create")
def create_team_org(
    name: str = Form(...),
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    org = CollaborationService(db).create_organization(current_user.id, name)
    return RedirectResponse(
        url=f"/teams?success=Created organization {org.name}.",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/jobs", response_class=HTMLResponse)
def jobs_page(
    request: Request,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    jobs = JobQueueService(db).list_jobs(current_user.id)
    return templates.TemplateResponse(
        request=request,
        name="pages/jobs.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "jobs",
            "page_title": "Background Jobs",
            "current_user": current_user,
            "jobs": jobs,
        },
    )


@router.get("/ops", response_class=HTMLResponse)
def ops_page(
    request: Request,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    metrics = OpsService(db).get_system_metrics()
    return templates.TemplateResponse(
        request=request,
        name="pages/ops.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "ops",
            "page_title": "Enterprise Operations",
            "current_user": current_user,
            "metrics": metrics,
        },
    )
