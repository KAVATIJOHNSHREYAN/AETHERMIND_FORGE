from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.dependencies import require_authenticated_user
from app.db.session import get_db
from app.models.user import User
from app.services.admin_governance_service import AdminGovernanceService
from app.services.ai_provider_service import AIProviderService
from app.services.automation_service import AutomationService
from app.services.collaboration_service import CollaborationService
from app.services.compliance_service import ComplianceService
from app.services.integration_hub_service import IntegrationHubService
from app.services.job_queue_service import JobQueueService
from app.services.ops_service import OpsService
from app.services.plugin_service import PluginService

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


@router.get("/plugins", response_class=HTMLResponse)
def plugins_page(
    request: Request,
    success: str | None = None,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    svc = PluginService(db)
    plugins = svc.list_plugins()
    suggested_plugins = svc.list_suggested_plugins()
    return templates.TemplateResponse(
        request=request,
        name="pages/plugins.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "plugins",
            "page_title": "Plugin Marketplace",
            "current_user": current_user,
            "plugins": plugins,
            "suggested_plugins": suggested_plugins,
            "success": success,
        },
    )


@router.post("/plugins/install")
def install_plugin(
    name: str = Form(...),
    version: str = Form("1.0.0"),
    description: str = Form(""),
    pip_package: str = Form(""),
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    from urllib.parse import quote
    try:
        p = PluginService(db).install_plugin(
            name, version=version, description=description, pip_package=pip_package
        )
    except Exception as exc:
        return RedirectResponse(url=f"/plugins?success={quote(f'Install error: {exc}')}", status_code=status.HTTP_303_SEE_OTHER)
    msg = f"Installed {p.name} ({pip_package})" if pip_package else f"Installed plugin {p.name} v{p.version}."
    return RedirectResponse(url=f"/plugins?success={quote(msg)}", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/plugins/{plugin_id}/toggle")
def toggle_plugin(
    plugin_id: int,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    PluginService(db).toggle_plugin(plugin_id)
    return RedirectResponse(url="/plugins", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/plugins/{plugin_id}/run")
def run_plugin(
    plugin_id: int,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    from urllib.parse import quote
    output = PluginService(db).execute_plugin(plugin_id)
    return RedirectResponse(url=f"/plugins?success={quote(output)}", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/plugins/{plugin_id}/uninstall")
def uninstall_plugin(
    plugin_id: int,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    PluginService(db).uninstall_plugin(plugin_id)
    return RedirectResponse(url="/plugins?success=Plugin uninstalled and files removed.", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/ai-studio", response_class=HTMLResponse)
def ai_studio_page(
    request: Request,
    success: str | None = None,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    svc = AIProviderService(db)
    return templates.TemplateResponse(
        request=request,
        name="pages/ai_studio.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "ai_studio",
            "page_title": "AI Provider & Prompt Studio",
            "current_user": current_user,
            "providers": svc.list_providers(),
            "prompts": svc.list_prompts(),
            "success": success,
        },
    )


@router.post("/ai-studio/providers")
def add_ai_provider(
    provider_name: str = Form(...),
    model_name: str = Form(...),
    base_url: str = Form(""),
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    AIProviderService(db).add_provider(provider_name, model_name, base_url=base_url or None)
    return RedirectResponse(url="/ai-studio?success=Added AI provider.", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/ai-studio/test")
def test_ai_provider(
    provider_id: int = Form(...),
    api_key: str = Form(""),
    prompt: str = Form("Hello!"),
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    from urllib.parse import quote
    result = AIProviderService(db).test_provider_live(provider_id, api_key, prompt)
    return RedirectResponse(url=f"/ai-studio?success={quote(result[:400])}", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/ai-studio/prompts")
def save_prompt_template(
    slug: str = Form(...),
    system_prompt: str = Form(...),
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    pt = AIProviderService(db).save_prompt(slug, system_prompt)
    return RedirectResponse(url=f"/ai-studio?success=Saved prompt {pt.slug} v{pt.version_number}.", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/security-center", response_class=HTMLResponse)
def security_center_page(
    request: Request,
    new_key: str | None = None,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    comp = ComplianceService(db)
    return templates.TemplateResponse(
        request=request,
        name="pages/security_center.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "security_center",
            "page_title": "Enterprise Security & Compliance",
            "current_user": current_user,
            "api_keys": comp.list_api_keys(current_user.id),
            "audit_events": comp.list_audit_events(),
            "new_key": new_key,
        },
    )


@router.post("/security-center/api-keys")
def create_enterprise_api_key(
    name: str = Form(...),
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    _, raw = ComplianceService(db).create_api_key(current_user.id, name)
    return RedirectResponse(url=f"/security-center?new_key={raw}", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/automation", response_class=HTMLResponse)
def automation_page(
    request: Request,
    success: str | None = None,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    workflows = AutomationService(db).list_workflows(current_user.id)
    return templates.TemplateResponse(
        request=request,
        name="pages/automation.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "automation",
            "page_title": "Automation Engine",
            "current_user": current_user,
            "workflows": workflows,
            "success": success,
        },
    )


@router.post("/automation/create")
def create_automation_workflow(
    name: str = Form(...),
    trigger_type: str = Form("manual"),
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    wf = AutomationService(db).create_workflow(current_user.id, name, trigger_type=trigger_type)
    return RedirectResponse(url=f"/automation?success=Created workflow {wf.name}.", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/automation/{workflow_id}/run")
def run_automation_workflow(
    workflow_id: int,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    from app.models.phase25_27 import AutomationWorkflow
    wf = db.get(AutomationWorkflow, workflow_id)
    if wf and wf.user_id == current_user.id:
        AutomationService(db).run_workflow(wf)
    return RedirectResponse(url="/automation?success=Workflow executed.", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/integrations", response_class=HTMLResponse)
def integrations_page(
    request: Request,
    success: str | None = None,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    integrations = IntegrationHubService(db).list_integrations(current_user.id)
    return templates.TemplateResponse(
        request=request,
        name="pages/integrations.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "integrations",
            "page_title": "Integration Hub",
            "current_user": current_user,
            "integrations": integrations,
            "success": success,
        },
    )


@router.post("/integrations/add")
def add_external_integration(
    provider: str = Form(...),
    name: str = Form(...),
    credential: str = Form(...),
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    rec = IntegrationHubService(db).add_integration(current_user.id, provider, name, credential)
    return RedirectResponse(url=f"/integrations?success=Connected {rec.provider} ({rec.name}).", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/admin", response_class=HTMLResponse)
def admin_console_page(
    request: Request,
    success: str | None = None,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    gov = AdminGovernanceService(db)
    return templates.TemplateResponse(
        request=request,
        name="pages/admin.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "admin",
            "page_title": "Admin Console",
            "current_user": current_user,
            "overview": gov.get_overview(),
            "flags": gov.list_feature_flags(),
            "success": success,
        },
    )


@router.post("/admin/flags")
def upsert_feature_flag(
    key: str = Form(...),
    enabled: bool = Form(True),
    description: str = Form(""),
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    flag = AdminGovernanceService(db).set_feature_flag(key, enabled, description)
    return RedirectResponse(url=f"/admin?success=Updated flag {flag.key}.", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/performance", response_class=HTMLResponse)
def performance_page(
    request: Request,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    metrics = OpsService(db).get_system_metrics()
    return templates.TemplateResponse(
        request=request,
        name="pages/performance.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "performance",
            "page_title": "Performance & Readiness",
            "current_user": current_user,
            "metrics": metrics,
        },
    )
