from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.dependencies import require_authenticated_user
from app.db.session import get_db
from app.models.repository import Repository
from app.models.user import User
from app.repositories.file_index_repository import FileIndexRepository
from app.repositories.workspace_repository import WorkspaceRepository
from app.services.scanner_service import ScannerService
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

    try:
        ws = WorkspaceService(db).clone_or_sync(
            current_user, repo, branch=branch or None
        )
    except WorkspaceError as exc:
        return RedirectResponse(
            url=f"/workspaces?error={str(exc)}",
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
