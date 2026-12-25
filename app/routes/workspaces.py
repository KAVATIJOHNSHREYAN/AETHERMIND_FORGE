import json
from fastapi import APIRouter, BackgroundTasks, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.dependencies import require_authenticated_user
from app.db.session import SessionLocal, get_db
from app.models.architecture import ArchitectureReport
from app.models.repository import Repository
from app.models.user import User
from app.repositories.analysis_repository import AnalysisRepository
from app.repositories.file_index_repository import FileIndexRepository
from app.repositories.workspace_repository import WorkspaceRepository
from app.services.ai_architect_service import AIArchitectService
from app.services.ai_engineering_service import AIEngineeringService
from app.services.api_discovery_service import APIDiscoveryService
from app.services.architecture_service import ArchitectureService
from app.services.copilot_service import CopilotService
from app.services.db_intel_service import DatabaseIntelService
from app.services.documentation_service import DocumentationService
from app.services.enterprise_report_service import EnterpriseReportService
from app.services.health_score_service import HealthScoreService
from app.services.pr_review_service import PRReviewService
from app.services.refactoring_planner_service import RefactoringPlannerService
from app.services.scanner_service import ScannerService
from app.services.security_intel_service import SecurityIntelService
from app.services.semantic_search_service import SemanticSearchService
from app.services.static_analysis_service import StaticAnalysisService
from app.services.workspace_service import WorkspaceError, WorkspaceService

router = APIRouter(tags=["workspaces"])
templates = Jinja2Templates(directory="app/templates")


@router.get("/workspaces", response_class=HTMLResponse)
def workspaces_page(
    request: Request,
    success: str | None = None,
    error: str | None = None,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Render managed repository workspaces (protected)."""
    settings = get_settings()
    items = WorkspaceRepository(db).list_for_user(current_user.id)
    return templates.TemplateResponse(
        request=request,
        name="pages/workspaces.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "workspaces",
            "page_title": "Workspaces",
            "current_user": current_user,
            "items": items,
            "success": success,
            "error": error,
        },
    )


@router.post("/workspaces/clone/{repo_id}")
def clone_repository(
    repo_id: int,
    branch: str = Form(""),
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Clone a synchronized repository into an isolated workspace."""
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
        ws = WorkspaceService(db).clone_or_sync(
            current_user, repo, branch=branch or None
        )
    except WorkspaceError as exc:
        db.rollback()
        logger.warning("Clone failed for repo %s: %s", repo_id, exc)
        return RedirectResponse(
            url=f"/workspaces?error={quote(str(exc))}",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except Exception as exc:
        db.rollback()
        logger.exception("Unexpected error cloning repo %s", repo_id)
        return RedirectResponse(
            url=f"/workspaces?error={quote(f'Clone failed: {exc}')}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    return RedirectResponse(
        url=f"/workspaces?success=Workspace ready for {repo.full_name} ({ws.active_branch}).",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/workspaces/{workspace_id}/branch")
def switch_workspace_branch(
    workspace_id: int,
    branch: str = Form(...),
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Switch active branch in an existing workspace."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(
            url="/workspaces?error=Workspace not found.",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    try:
        updated = WorkspaceService(db).switch_branch(ws, branch)
    except WorkspaceError as exc:
        return RedirectResponse(
            url=f"/workspaces?error={str(exc)}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    return RedirectResponse(
        url=f"/workspaces?success=Switched to branch {updated.active_branch}.",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/workspaces/{workspace_id}/delete")
def delete_workspace(
    workspace_id: int,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Delete a workspace and clean up its local files."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(
            url="/workspaces?error=Workspace not found.",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    WorkspaceService(db).delete_workspace(ws)
    return RedirectResponse(
        url="/workspaces?success=Workspace deleted and storage cleaned up.",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/workspaces/{workspace_id}/scan")
def scan_workspace(
    workspace_id: int,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Run the project scanner and file indexer on a workspace."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(
            url="/workspaces?error=Workspace not found.",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    count = ScannerService(db).scan_workspace(ws)
    return RedirectResponse(
        url=f"/workspaces/{workspace_id}/explorer?success=Indexed {count} files successfully.",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/workspaces/{workspace_id}/explorer", response_class=HTMLResponse)
def workspace_explorer(
    request: Request,
    workspace_id: int,
    q: str = "",
    success: str | None = None,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Render the interactive file explorer and language distribution for a workspace."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(
            url="/workspaces?error=Workspace not found.",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    settings = get_settings()
    repo = db.get(Repository, ws.repository_id)
    index_repo = FileIndexRepository(db)
    files = index_repo.list_for_workspace(ws.id, search=q)
    lang_stats = index_repo.get_language_distribution(ws.id)

    # Group files by parent directory for expandable folder view
    folders: dict[str, list] = {}
    for f in files:
        key = f.parent_dir or "(root)"
        folders.setdefault(key, []).append(f)

    total_files = sum(row[1] for row in lang_stats)
    total_lines = sum(row[2] for row in lang_stats)

    return templates.TemplateResponse(
        request=request,
        name="pages/explorer.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "workspaces",
            "page_title": f"Explorer — {repo.name if repo else 'Workspace'}",
            "current_user": current_user,
            "workspace": ws,
            "repo": repo,
            "folders": folders,
            "lang_stats": lang_stats,
            "total_files": total_files,
            "total_lines": total_lines,
            "search": q,
            "success": success,
        },
    )


def _run_analysis_bg(workspace_id: int) -> None:
    db = SessionLocal()
    try:
        from app.models.workspace import Workspace
        ws = db.get(Workspace, workspace_id)
        if ws:
            StaticAnalysisService(db).analyze_workspace(ws)
    finally:
        db.close()


@router.post("/workspaces/{workspace_id}/analyze")
def analyze_workspace(
    workspace_id: int,
    background_tasks: BackgroundTasks,
    async_mode: bool = False,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Run static code analysis on a workspace (sync or background)."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(
            url="/workspaces?error=Workspace not found.",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    if async_mode:
        background_tasks.add_task(_run_analysis_bg, ws.id)
        return RedirectResponse(
            url=f"/workspaces/{workspace_id}/analysis?success=Static analysis started in background.",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    report = StaticAnalysisService(db).analyze_workspace(ws)
    return RedirectResponse(
        url=f"/workspaces/{workspace_id}/analysis?success=Analyzed {report.files_analyzed} files (Quality Score: {report.quality_score}).",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/workspaces/{workspace_id}/analysis", response_class=HTMLResponse)
def workspace_analysis(
    request: Request,
    workspace_id: int,
    sort: str = "complexity",
    success: str | None = None,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Render the static code analysis dashboard for a workspace."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(
            url="/workspaces?error=Workspace not found.",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    settings = get_settings()
    repo = db.get(Repository, ws.repository_id)
    if not FileIndexRepository(db).list_for_workspace(ws.id, limit=1):
        ScannerService(db).scan_workspace(ws)
    analysis_repo = AnalysisRepository(db)
    report = analysis_repo.get_report_by_workspace(ws.id)
    if not report:
        report = StaticAnalysisService(db).analyze_workspace(ws)
    file_analyses = analysis_repo.list_file_analyses(report.id, sort_by=sort) if report else []
    breakdown = json.loads(report.summary_json) if report else {}

    return templates.TemplateResponse(
        request=request,
        name="pages/analysis.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "workspaces",
            "page_title": f"Analysis — {repo.name if repo else 'Workspace'}",
            "current_user": current_user,
            "workspace": ws,
            "repo": repo,
            "report": report,
            "file_analyses": file_analyses,
            "breakdown": breakdown,
            "sort": sort,
            "success": success,
        },
    )


@router.get("/workspaces/{workspace_id}/analysis/file/{file_analysis_id}", response_class=HTMLResponse)
def file_inspection_page(
    request: Request,
    workspace_id: int,
    file_analysis_id: int,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Render detailed static analysis inspection for a single file."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    analysis_repo = AnalysisRepository(db)
    report = analysis_repo.get_report_by_workspace(ws.id)
    fa = analysis_repo.get_file_analysis(file_analysis_id, report.id) if report else None
    if not fa:
        return RedirectResponse(url=f"/workspaces/{workspace_id}/analysis", status_code=status.HTTP_303_SEE_OTHER)

    settings = get_settings()
    return templates.TemplateResponse(
        request=request,
        name="pages/file_inspection.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "workspaces",
            "page_title": f"Inspect — {fa.relative_path}",
            "current_user": current_user,
            "workspace": ws,
            "fa": fa,
            "issues": json.loads(fa.issues_json),
            "metrics": json.loads(fa.metrics_json),
        },
    )


@router.post("/workspaces/{workspace_id}/architecture/discover")
def discover_architecture(
    workspace_id: int,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Run architecture discovery on an indexed workspace."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    report = ArchitectureService(db).discover(ws)
    return RedirectResponse(
        url=f"/workspaces/{workspace_id}/architecture?success=Detected {report.detected_pattern} ({report.confidence_score}% confidence).",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/workspaces/{workspace_id}/architecture", response_class=HTMLResponse)
def workspace_architecture(
    request: Request,
    workspace_id: int,
    success: str | None = None,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Render the interactive architecture discovery dashboard."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    settings = get_settings()
    repo = db.get(Repository, ws.repository_id)
    if not FileIndexRepository(db).list_for_workspace(ws.id, limit=1):
        ScannerService(db).scan_workspace(ws)
    report = db.scalar(
        select(ArchitectureReport).where(ArchitectureReport.workspace_id == ws.id)
    )
    if not report:
        report = ArchitectureService(db).discover(ws)

    return templates.TemplateResponse(
        request=request,
        name="pages/architecture.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "workspaces",
            "page_title": f"Architecture — {repo.name if repo else 'Workspace'}",
            "current_user": current_user,
            "workspace": ws,
            "repo": repo,
            "report": report,
            "layers": json.loads(report.layers_json) if report else [],
            "components": json.loads(report.components_json) if report else [],
            "dependencies": json.loads(report.dependencies_json) if report else [],
            "circular_deps": json.loads(report.circular_deps_json) if report else [],
            "success": success,
        },
    )


@router.post("/workspaces/{workspace_id}/security/scan")
def run_security_scan(
    workspace_id: int,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Run security & dependency intelligence scan on a workspace."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    report = SecurityIntelService(db).scan_workspace(ws)
    return RedirectResponse(
        url=f"/workspaces/{workspace_id}/security?success=Security scan complete (Score: {report.security_score}/100).",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/workspaces/{workspace_id}/security", response_class=HTMLResponse)
def workspace_security(
    request: Request,
    workspace_id: int,
    severity: str = "",
    q: str = "",
    success: str | None = None,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Render the security & dependency intelligence dashboard."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    settings = get_settings()
    repo = db.get(Repository, ws.repository_id)
    if not FileIndexRepository(db).list_for_workspace(ws.id, limit=1):
        ScannerService(db).scan_workspace(ws)
    sec_svc = SecurityIntelService(db)
    history = sec_svc.list_history(ws.id)
    if not history:
        sec_svc.scan_workspace(ws)
        history = sec_svc.list_history(ws.id)
    latest = history[0] if history else None
    findings = sec_svc.list_findings(latest.id, severity=severity, search=q) if latest else []
    dependencies = json.loads(latest.dependencies_json) if latest else []

    return templates.TemplateResponse(
        request=request,
        name="pages/security.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "workspaces",
            "page_title": f"Security — {repo.name if repo else 'Workspace'}",
            "current_user": current_user,
            "workspace": ws,
            "repo": repo,
            "report": latest,
            "history": history,
            "findings": findings,
            "dependencies": dependencies,
            "severity": severity,
            "search": q,
            "success": success,
        },
    )


@router.get("/workspaces/{workspace_id}/assistant", response_class=HTMLResponse)
def workspace_assistant(
    request: Request,
    workspace_id: int,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Render the repository-isolated AI Engineering Assistant."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    settings = get_settings()
    repo = db.get(Repository, ws.repository_id)
    ai_svc = AIEngineeringService(db)
    conv = ai_svc.get_or_create_conversation(current_user.id, ws.id)
    messages = ai_svc.list_messages(conv.id)
    parsed_messages = [
        {
            "role": m.role,
            "content": m.content,
            "references": json.loads(m.references_json),
            "created_at": m.created_at,
        }
        for m in messages
    ]

    return templates.TemplateResponse(
        request=request,
        name="pages/assistant.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "workspaces",
            "page_title": f"AI Assistant — {repo.name if repo else 'Workspace'}",
            "current_user": current_user,
            "workspace": ws,
            "repo": repo,
            "messages": parsed_messages,
        },
    )


@router.post("/workspaces/{workspace_id}/assistant/ask")
def ask_assistant(
    workspace_id: int,
    question: str = Form(...),
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Submit an engineering question to the AI Engineering Assistant."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    if question.strip():
        AIEngineeringService(db).ask(current_user.id, ws, question)

    return RedirectResponse(
        url=f"/workspaces/{workspace_id}/assistant",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/workspaces/{workspace_id}/docs", response_class=HTMLResponse)
def workspace_docs(
    request: Request,
    workspace_id: int,
    version_id: int | None = None,
    success: str | None = None,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Render the AI Documentation & README Generator editor."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    settings = get_settings()
    repo = db.get(Repository, ws.repository_id)
    if not FileIndexRepository(db).list_for_workspace(ws.id, limit=1):
        ScannerService(db).scan_workspace(ws)
    doc_svc = DocumentationService(db)
    versions = doc_svc.list_versions(ws.id)
    if not versions:
        doc_svc.generate(ws)
        versions = doc_svc.list_versions(ws.id)
    active_doc = (
        doc_svc.get_version(version_id, ws.id)
        if version_id
        else (versions[0] if versions else None)
    )

    return templates.TemplateResponse(
        request=request,
        name="pages/docs.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "workspaces",
            "page_title": f"Docs — {repo.name if repo else 'Workspace'}",
            "current_user": current_user,
            "workspace": ws,
            "repo": repo,
            "versions": versions,
            "active_doc": active_doc,
            "success": success,
        },
    )


@router.post("/workspaces/{workspace_id}/docs/generate")
def generate_workspace_docs(
    workspace_id: int,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Generate a new versioned README/documentation from repository intelligence."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    doc = DocumentationService(db).generate(ws)
    return RedirectResponse(
        url=f"/workspaces/{workspace_id}/docs?version_id={doc.id}&success=Generated documentation v{doc.version_number}.",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/workspaces/{workspace_id}/docs/{doc_id}/save")
def save_workspace_docs(
    workspace_id: int,
    doc_id: int,
    content_markdown: str = Form(...),
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Save edits to a documentation version."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    doc_svc = DocumentationService(db)
    doc = doc_svc.get_version(doc_id, ws.id)
    if doc:
        doc_svc.save_edit(doc, content_markdown)

    return RedirectResponse(
        url=f"/workspaces/{workspace_id}/docs?version_id={doc_id}&success=Documentation saved.",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/workspaces/{workspace_id}/docs/{doc_id}/export")
def export_workspace_docs(
    workspace_id: int,
    doc_id: int,
    fmt: str = "md",
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Export documentation as Markdown or HTML."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    doc_svc = DocumentationService(db)
    doc = doc_svc.get_version(doc_id, ws.id)
    if not doc:
        return RedirectResponse(url=f"/workspaces/{workspace_id}/docs", status_code=status.HTTP_303_SEE_OTHER)

    if fmt == "pdf":
        from app.utils.pdf_export import build_simple_pdf
        pdf_bytes = build_simple_pdf(f"{doc.title} v{doc.version_number}", doc.content_markdown)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="README-v{doc.version_number}.pdf"'},
        )
    if fmt == "html":
        return Response(
            content=doc_svc.export_html(doc),
            media_type="text/html",
            headers={"Content-Disposition": f'attachment; filename="README-v{doc.version_number}.html"'},
        )
    return Response(
        content=doc.content_markdown,
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="README-v{doc.version_number}.md"'},
    )


@router.get("/workspaces/{workspace_id}/health", response_class=HTMLResponse)
def workspace_health(
    request: Request,
    workspace_id: int,
    success: str | None = None,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Render the unified Engineering Health & Score dashboard."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    settings = get_settings()
    repo = db.get(Repository, ws.repository_id)
    if not FileIndexRepository(db).list_for_workspace(ws.id, limit=1):
        ScannerService(db).scan_workspace(ws)
    health_svc = HealthScoreService(db)
    history = health_svc.list_history(ws.id)
    if not history:
        health_svc.compute_snapshot(ws)
        history = health_svc.list_history(ws.id)
    latest = history[0] if history else None

    return templates.TemplateResponse(
        request=request,
        name="pages/health.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "workspaces",
            "page_title": f"Health — {repo.name if repo else 'Workspace'}",
            "current_user": current_user,
            "workspace": ws,
            "repo": repo,
            "snapshot": latest,
            "history": history,
            "explanations": json.loads(latest.explanations_json) if latest else {},
            "recommendations": json.loads(latest.recommendations_json) if latest else [],
            "success": success,
        },
    )


@router.post("/workspaces/{workspace_id}/health/compute")
def compute_workspace_health(
    workspace_id: int,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Compute a new deterministic engineering health snapshot."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    snap = HealthScoreService(db).compute_snapshot(ws)
    return RedirectResponse(
        url=f"/workspaces/{workspace_id}/health?success=Computed Engineering Score: {snap.overall_score}/100.",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/workspaces/{workspace_id}/health/export")
def export_workspace_health(
    workspace_id: int,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Export latest engineering health report as JSON."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    history = HealthScoreService(db).list_history(ws.id)
    if not history:
        return RedirectResponse(url=f"/workspaces/{workspace_id}/health", status_code=status.HTTP_303_SEE_OTHER)

    snap = history[0]
    payload = {
        "workspace_id": ws.id,
        "overall_score": snap.overall_score,
        "scores": {
            "architecture": snap.architecture_score,
            "maintainability": snap.maintainability_score,
            "complexity": snap.complexity_score,
            "documentation": snap.documentation_score,
            "dependency": snap.dependency_score,
            "security": snap.security_score,
            "organization": snap.organization_score,
            "testing": snap.testing_score,
            "configuration": snap.config_score,
        },
        "explanations": json.loads(snap.explanations_json),
        "recommendations": json.loads(snap.recommendations_json),
        "created_at": snap.created_at.isoformat(),
    }
    return Response(
        content=json.dumps(payload, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="health-report-ws-{ws.id}.json"'},
    )


@router.get("/workspaces/{workspace_id}/refactor", response_class=HTMLResponse)
def workspace_refactor(
    request: Request,
    workspace_id: int,
    plan_id: int | None = None,
    q: str = "",
    success: str | None = None,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Render the AI Refactoring & Improvement Planner."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    settings = get_settings()
    repo = db.get(Repository, ws.repository_id)
    if not FileIndexRepository(db).list_for_workspace(ws.id, limit=1):
        ScannerService(db).scan_workspace(ws)
    planner = RefactoringPlannerService(db)
    plans = planner.list_plans(ws.id)
    if not plans:
        planner.generate_plan(ws)
        plans = planner.list_plans(ws.id)
    active_plan = planner.get_plan(plan_id, ws.id) if plan_id else (plans[0] if plans else None)
    items = planner.list_items(active_plan.id, search=q) if active_plan else []

    return templates.TemplateResponse(
        request=request,
        name="pages/refactor.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "workspaces",
            "page_title": f"Refactor Plan — {repo.name if repo else 'Workspace'}",
            "current_user": current_user,
            "workspace": ws,
            "repo": repo,
            "plans": plans,
            "active_plan": active_plan,
            "items": items,
            "search": q,
            "success": success,
        },
    )


@router.post("/workspaces/{workspace_id}/refactor/generate")
def generate_refactor_plan(
    workspace_id: int,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Generate a new prioritized refactoring roadmap."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    plan = RefactoringPlannerService(db).generate_plan(ws)
    return RedirectResponse(
        url=f"/workspaces/{workspace_id}/refactor?plan_id={plan.id}&success=Generated Refactoring Plan v{plan.version_number} ({plan.total_items} items).",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/workspaces/{workspace_id}/refactor/{plan_id}/export")
def export_refactor_plan(
    workspace_id: int,
    plan_id: int,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Export refactoring roadmap as JSON."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    planner = RefactoringPlannerService(db)
    plan = planner.get_plan(plan_id, ws.id)
    if not plan:
        return RedirectResponse(url=f"/workspaces/{workspace_id}/refactor", status_code=status.HTTP_303_SEE_OTHER)

    items = planner.list_items(plan.id)
    payload = {
        "workspace_id": ws.id,
        "version": plan.version_number,
        "total_items": plan.total_items,
        "items": [
            {
                "order": it.implementation_order,
                "priority": it.priority,
                "category": it.category,
                "target_file": it.target_file,
                "title": it.title,
                "why": it.why,
                "violated_principle": it.violated_principle,
                "how_to_improve": it.how_to_improve,
                "effort": it.effort,
                "expected_benefit": it.expected_benefit,
                "risks": it.risks,
            }
            for it in items
        ],
    }
    return Response(
        content=json.dumps(payload, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="refactor-plan-v{plan.version_number}.json"'},
    )


@router.get("/workspaces/{workspace_id}/apis", response_class=HTMLResponse)
def workspace_apis(
    request: Request,
    workspace_id: int,
    method: str = "",
    q: str = "",
    success: str | None = None,
    test_result: str | None = None,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Render the API Discovery & Interactive Explorer."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    settings = get_settings()
    repo = db.get(Repository, ws.repository_id)
    if not FileIndexRepository(db).list_for_workspace(ws.id, limit=1):
        ScannerService(db).scan_workspace(ws)
    api_svc = APIDiscoveryService(db)
    report = api_svc.get_latest_report(ws.id)
    if not report:
        report = api_svc.discover(ws)
    endpoints = api_svc.list_endpoints(report.id, method=method, search=q) if report else []

    return templates.TemplateResponse(
        request=request,
        name="pages/apis.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "workspaces",
            "page_title": f"API Explorer — {repo.name if repo else 'Workspace'}",
            "current_user": current_user,
            "workspace": ws,
            "repo": repo,
            "report": report,
            "endpoints": endpoints,
            "method": method,
            "search": q,
            "success": success,
            "test_result": test_result,
        },
    )


@router.post("/workspaces/{workspace_id}/apis/discover")
def discover_workspace_apis(
    workspace_id: int,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Run static API discovery on a workspace."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    report = APIDiscoveryService(db).discover(ws)
    return RedirectResponse(
        url=f"/workspaces/{workspace_id}/apis?success=Discovered {report.total_endpoints} API endpoints.",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/workspaces/{workspace_id}/apis/test")
def test_workspace_api(
    workspace_id: int,
    base_url: str = Form("http://127.0.0.1:8000"),
    method: str = Form("GET"),
    path: str = Form("/api/v1/health"),
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Safely test a discovered endpoint against an authorized/local deployment."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    res = APIDiscoveryService(db).test_endpoint_safely(base_url, method, path)
    summary = f"HTTP {res.get('status_code')} — {res.get('error') or 'OK'}"
    return RedirectResponse(
        url=f"/workspaces/{workspace_id}/apis?test_result={summary}",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/workspaces/{workspace_id}/database", response_class=HTMLResponse)
def workspace_database(
    request: Request,
    workspace_id: int,
    success: str | None = None,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Render Database Intelligence & Mermaid ER Diagram."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    settings = get_settings()
    repo = db.get(Repository, ws.repository_id)
    if not FileIndexRepository(db).list_for_workspace(ws.id, limit=1):
        ScannerService(db).scan_workspace(ws)
    db_svc = DatabaseIntelService(db)
    report = db_svc.get_latest(ws.id)
    if not report:
        report = db_svc.discover(ws)

    return templates.TemplateResponse(
        request=request,
        name="pages/database.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "workspaces",
            "page_title": f"Database Intel — {repo.name if repo else 'Workspace'}",
            "current_user": current_user,
            "workspace": ws,
            "repo": repo,
            "report": report,
            "tables": json.loads(report.tables_json) if report else [],
            "optimizations": json.loads(report.optimizations_json) if report else [],
            "success": success,
        },
    )


@router.post("/workspaces/{workspace_id}/database/discover")
def discover_workspace_database(
    workspace_id: int,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Run database intelligence discovery on a workspace."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    report = DatabaseIntelService(db).discover(ws)
    return RedirectResponse(
        url=f"/workspaces/{workspace_id}/database?success=Discovered {report.total_tables} tables and {report.total_relationships} relationships.",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/workspaces/{workspace_id}/architect", response_class=HTMLResponse)
def workspace_architect(
    request: Request,
    workspace_id: int,
    plan_id: int | None = None,
    success: str | None = None,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Render the AI Software Architect & System Evolution Planner."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    settings = get_settings()
    repo = db.get(Repository, ws.repository_id)
    arch_svc = AIArchitectService(db)
    plans = arch_svc.list_plans(ws.id)
    active_plan = arch_svc.get_plan(plan_id, ws.id) if plan_id else (plans[0] if plans else None)

    return templates.TemplateResponse(
        request=request,
        name="pages/architect.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "workspaces",
            "page_title": f"AI Architect — {repo.name if repo else 'Workspace'}",
            "current_user": current_user,
            "workspace": ws,
            "repo": repo,
            "plans": plans,
            "active_plan": active_plan,
            "risks": json.loads(active_plan.risks_json) if active_plan else [],
            "success": success,
        },
    )


@router.post("/workspaces/{workspace_id}/architect/plan")
def create_architect_plan(
    workspace_id: int,
    requirement: str = Form(...),
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Generate a new AI Software Architect evolution plan."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    plan = AIArchitectService(db).create_evolution_plan(current_user.id, ws, requirement)
    return RedirectResponse(
        url=f"/workspaces/{workspace_id}/architect?plan_id={plan.id}&success=Generated Evolution Strategy v{plan.version_number}.",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/workspaces/{workspace_id}/search", response_class=HTMLResponse)
def workspace_semantic_search(
    request: Request,
    workspace_id: int,
    q: str = "",
    success: str | None = None,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Render Semantic Code Search & Knowledge Graph."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    settings = get_settings()
    repo = db.get(Repository, ws.repository_id)
    results = SemanticSearchService(db).search(ws.id, q) if q.strip() else []
    return templates.TemplateResponse(
        request=request,
        name="pages/search.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "workspaces",
            "page_title": f"Semantic Search — {repo.name if repo else 'Workspace'}",
            "current_user": current_user,
            "workspace": ws,
            "repo": repo,
            "query": q,
            "results": results,
            "success": success,
        },
    )


@router.post("/workspaces/{workspace_id}/search/index")
def build_semantic_index(
    workspace_id: int,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)
    count = SemanticSearchService(db).build_index(ws)
    return RedirectResponse(
        url=f"/workspaces/{workspace_id}/search?success=Indexed {count} files for semantic search.",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/workspaces/{workspace_id}/pr-review", response_class=HTMLResponse)
def workspace_pr_review(
    request: Request,
    workspace_id: int,
    success: str | None = None,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Render AI Pull Request & Diff Review dashboard."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    settings = get_settings()
    repo = db.get(Repository, ws.repository_id)
    reviews = PRReviewService(db).list_reviews(ws.id)
    latest = reviews[0] if reviews else None
    return templates.TemplateResponse(
        request=request,
        name="pages/pr_review.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "workspaces",
            "page_title": f"PR Review — {repo.name if repo else 'Workspace'}",
            "current_user": current_user,
            "workspace": ws,
            "repo": repo,
            "review": latest,
            "findings": json.loads(latest.findings_json) if latest else [],
            "success": success,
        },
    )


@router.post("/workspaces/{workspace_id}/pr-review/run")
def run_pr_review(
    workspace_id: int,
    base_ref: str = Form("HEAD~1"),
    head_ref: str = Form("HEAD"),
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)
    rep = PRReviewService(db).review_diff(ws, base_ref=base_ref, head_ref=head_ref)
    return RedirectResponse(
        url=f"/workspaces/{workspace_id}/pr-review?success=Review complete (Merge Readiness: {rep.merge_readiness_score}/100).",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/workspaces/{workspace_id}/reports", response_class=HTMLResponse)
def workspace_reports(
    request: Request,
    workspace_id: int,
    success: str | None = None,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Render Enterprise Reporting & Export Center."""
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    settings = get_settings()
    repo = db.get(Repository, ws.repository_id)
    reports = EnterpriseReportService(db).list_reports(ws.id)
    return templates.TemplateResponse(
        request=request,
        name="pages/reports.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "workspaces",
            "page_title": f"Reports — {repo.name if repo else 'Workspace'}",
            "current_user": current_user,
            "workspace": ws,
            "repo": repo,
            "reports": reports,
            "success": success,
        },
    )


@router.post("/workspaces/{workspace_id}/reports/generate")
def generate_enterprise_report(
    workspace_id: int,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)
    rep = EnterpriseReportService(db).generate(ws)
    return RedirectResponse(
        url=f"/workspaces/{workspace_id}/reports?success=Generated Executive Report v{rep.version_number}.",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/workspaces/{workspace_id}/reports/{report_id}/export")
def export_enterprise_report(
    workspace_id: int,
    report_id: int,
    fmt: str = "md",
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)
    svc = EnterpriseReportService(db)
    rep = svc.get_report(report_id, ws.id)
    if not rep:
        return RedirectResponse(url=f"/workspaces/{workspace_id}/reports", status_code=status.HTTP_303_SEE_OTHER)
    if fmt == "pdf":
        from app.utils.pdf_export import build_simple_pdf
        pdf_bytes = build_simple_pdf(f"{rep.title} v{rep.version_number}", rep.content_markdown)
        return Response(content=pdf_bytes, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="report-v{rep.version_number}.pdf"'})
    if fmt == "html":
        return Response(content=svc.export_html(rep), media_type="text/html", headers={"Content-Disposition": f'attachment; filename="report-v{rep.version_number}.html"'})
    if fmt == "json":
        return Response(content=rep.payload_json, media_type="application/json", headers={"Content-Disposition": f'attachment; filename="report-v{rep.version_number}.json"'})
    return Response(content=rep.content_markdown, media_type="text/markdown", headers={"Content-Disposition": f'attachment; filename="report-v{rep.version_number}.md"'})


@router.get("/workspaces/{workspace_id}/copilot", response_class=HTMLResponse)
def workspace_copilot(
    request: Request,
    workspace_id: int,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)
    settings = get_settings()
    repo = db.get(Repository, ws.repository_id)
    sessions = CopilotService(db).list_sessions(current_user.id, ws.id)
    return templates.TemplateResponse(
        request=request,
        name="pages/copilot.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "workspaces",
            "page_title": f"Copilot — {repo.name if repo else 'Workspace'}",
            "current_user": current_user,
            "workspace": ws,
            "repo": repo,
            "sessions": sessions,
        },
    )


@router.post("/workspaces/{workspace_id}/copilot/ask")
def ask_workspace_copilot(
    workspace_id: int,
    question: str = Form(...),
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)
    if question.strip():
        CopilotService(db).ask_copilot(current_user.id, ws, question)
    return RedirectResponse(url=f"/workspaces/{workspace_id}/copilot", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/workspaces/{workspace_id}/file", response_class=HTMLResponse)
def workspace_code_viewer(
    request: Request,
    workspace_id: int,
    path: str,
    success: str | None = None,
    error: str | None = None,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Interactive code viewer with inline security findings and permitted GitHub push."""
    from pathlib import Path
    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    root = Path(ws.local_path).resolve()
    target = (root / path).resolve()
    if not str(target).startswith(str(root)) or not target.is_file():
        return RedirectResponse(url=f"/workspaces/{workspace_id}/explorer", status_code=status.HTTP_303_SEE_OTHER)

    content = target.read_text(encoding="utf-8", errors="ignore")
    sec_hist = SecurityIntelService(db).list_history(ws.id)
    file_findings = (
        [f for f in SecurityIntelService(db).list_findings(sec_hist[0].id) if f.file_path == path]
        if sec_hist
        else []
    )
    settings = get_settings()
    return templates.TemplateResponse(
        request=request,
        name="pages/code_viewer.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "active_page": "workspaces",
            "page_title": f"Code — {path}",
            "current_user": current_user,
            "workspace": ws,
            "rel_path": path,
            "content": content,
            "line_count": len(content.splitlines()),
            "file_findings": file_findings,
            "success": success,
            "error": error,
        },
    )


@router.post("/workspaces/{workspace_id}/file/commit")
def commit_and_push_workspace_file(
    workspace_id: int,
    rel_path: str = Form(...),
    new_content: str = Form(...),
    commit_message: str = Form(...),
    confirm_push: str = Form(""),
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Commit and push a user-edited file to GitHub ONLY when explicitly permitted."""
    from pathlib import Path
    import subprocess
    from urllib.parse import quote
    from app.core.security import decrypt_token

    ws = WorkspaceRepository(db).get_by_id(workspace_id, current_user.id)
    if not ws:
        return RedirectResponse(url="/workspaces?error=Workspace not found.", status_code=status.HTTP_303_SEE_OTHER)

    if confirm_push != "yes":
        return RedirectResponse(
            url=f"/workspaces/{workspace_id}/file?path={quote(rel_path)}&error=Permission checkbox is required to push to GitHub.",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    root = Path(ws.local_path).resolve()
    target = (root / rel_path).resolve()
    if not str(target).startswith(str(root)) or not target.is_file():
        return RedirectResponse(url=f"/workspaces/{workspace_id}/explorer", status_code=status.HTTP_303_SEE_OTHER)

    target.write_text(new_content, encoding="utf-8")
    subprocess.run(["git", "add", rel_path], cwd=str(root), check=False, capture_output=True)
    commit_res = subprocess.run(
        ["git", "commit", "-m", commit_message.strip() or f"chore: update {rel_path}"],
        cwd=str(root),
        capture_output=True,
        text=True,
        check=False,
    )
    if commit_res.returncode != 0:
        return RedirectResponse(
            url=f"/workspaces/{workspace_id}/file?path={quote(rel_path)}&error={quote('No changes to commit or git commit failed.')}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    # Push using encrypted GitHub token if available
    repo = db.get(Repository, ws.repository_id)
    push_target = "origin"
    if repo and current_user.github_token_encrypted:
        token = decrypt_token(current_user.github_token_encrypted)
        if token and repo.html_url and repo.html_url.startswith("https://"):
            base = repo.html_url if repo.html_url.endswith(".git") else f"{repo.html_url}.git"
            push_target = base.replace("https://", f"https://x-access-token:{token}@", 1)

    push_res = subprocess.run(
        ["git", "push", push_target, ws.active_branch],
        cwd=str(root),
        capture_output=True,
        text=True,
        check=False,
    )
    if push_res.returncode != 0:
        return RedirectResponse(
            url=f"/workspaces/{workspace_id}/file?path={quote(rel_path)}&error={quote('Committed locally, but push to GitHub failed (check write permissions).')}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    return RedirectResponse(
        url=f"/workspaces/{workspace_id}/file?path={quote(rel_path)}&success={quote(f'Committed and pushed {rel_path} to GitHub ({ws.active_branch})!')}",
        status_code=status.HTTP_303_SEE_OTHER,
    )
