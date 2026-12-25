import secrets
from urllib.parse import quote
from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.dependencies import get_current_user_optional, require_authenticated_user
from app.core.security import (
    create_access_token,
    create_oauth_state_token,
    decode_oauth_state_token,
)
from app.db.session import get_db
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.auth import ProfileUpdateSchema, UserLoginSchema, UserRegisterSchema
from app.services.auth_service import AuthError, AuthService
from app.services.github_service import GitHubAPIError, GitHubService
from app.utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(tags=["auth"])
templates = Jinja2Templates(directory="app/templates")


def _auth_context(
    request: Request,
    page_title: str,
    active_page: str,
    current_user: User | None = None,
    **extra,
) -> dict:
    settings = get_settings()
    ctx = {
        "request": request,
        "app_name": settings.APP_NAME,
        "app_version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "active_page": active_page,
        "page_title": page_title,
        "current_user": current_user,
    }
    ctx.update(extra)
    return ctx


def _set_session_cookie(response: RedirectResponse, user: User) -> None:
    settings = get_settings()
    token = create_access_token(subject=str(user.id), role=user.role)
    response.set_cookie(
        key=settings.COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
    )


@router.get("/login", response_class=HTMLResponse)
def login_page(
    request: Request,
    next: str = "/dashboard",
    current_user: User | None = Depends(get_current_user_optional),
):
    if current_user is not None:
        return RedirectResponse(url="/dashboard", status_code=status.HTTP_303_SEE_OTHER)
    return templates.TemplateResponse(
        request=request,
        name="pages/login.html",
        context=_auth_context(request, "Sign In", "login", next_url=next),
    )


@router.post("/login")
def login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    next_url: str = Form("/dashboard"),
    db: Session = Depends(get_db),
):
    try:
        payload = UserLoginSchema(email=email, password=password)
        user = AuthService(db).authenticate_user(payload)
    except (ValidationError, AuthError) as exc:
        error_msg = exc.errors()[0]["msg"] if isinstance(exc, ValidationError) else str(exc)
        return templates.TemplateResponse(
            request=request,
            name="pages/login.html",
            context=_auth_context(
                request,
                "Sign In",
                "login",
                error=error_msg,
                email=email,
                next_url=next_url,
            ),
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    except Exception as exc:
        db.rollback()
        logger.exception("Unexpected error during login for %s: %s", email, exc)
        return templates.TemplateResponse(
            request=request,
            name="pages/login.html",
            context=_auth_context(
                request,
                "Sign In",
                "login",
                error=f"Sign-in failed due to a server error: {type(exc).__name__}. Please try again.",
                email=email,
                next_url=next_url,
            ),
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    target = next_url if next_url.startswith("/") else "/dashboard"
    response = RedirectResponse(url=target, status_code=status.HTTP_303_SEE_OTHER)
    _set_session_cookie(response, user)
    return response


@router.get("/register", response_class=HTMLResponse)
def register_page(
    request: Request,
    current_user: User | None = Depends(get_current_user_optional),
):
    if current_user is not None:
        return RedirectResponse(url="/dashboard", status_code=status.HTTP_303_SEE_OTHER)
    return templates.TemplateResponse(
        request=request,
        name="pages/register.html",
        context=_auth_context(request, "Create Account", "register"),
    )


@router.post("/register")
def register_submit(
    request: Request,
    email: str = Form(...),
    username: str = Form(...),
    full_name: str = Form(""),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    try:
        payload = UserRegisterSchema(
            email=email,
            username=username,
            full_name=full_name or None,
            password=password,
        )
        user = AuthService(db).register_user(payload)
    except (ValidationError, AuthError) as exc:
        error_msg = exc.errors()[0]["msg"] if isinstance(exc, ValidationError) else str(exc)
        return templates.TemplateResponse(
            request=request,
            name="pages/register.html",
            context=_auth_context(
                request,
                "Create Account",
                "register",
                error=error_msg,
                email=email,
                username=username,
                full_name=full_name,
            ),
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    except Exception as exc:
        db.rollback()
        logger.exception("Unexpected error during registration for %s: %s", email, exc)
        return templates.TemplateResponse(
            request=request,
            name="pages/register.html",
            context=_auth_context(
                request,
                "Create Account",
                "register",
                error=f"Registration failed: {type(exc).__name__} — {exc}",
                email=email,
                username=username,
                full_name=full_name,
            ),
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    response = RedirectResponse(url="/dashboard", status_code=status.HTTP_303_SEE_OTHER)
    _set_session_cookie(response, user)
    return response


@router.post("/logout")
def logout_submit():
    settings = get_settings()
    response = RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    response.delete_cookie(key=settings.COOKIE_NAME, path="/")
    return response


@router.get("/profile", response_class=HTMLResponse)
def profile_page(
    request: Request,
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    from sqlalchemy import func, select
    from app.models.health_snapshot import EngineeringHealthSnapshot
    from app.models.repository import Repository
    from app.models.workspace import Workspace

    repo_count = db.scalar(
        select(func.count(Repository.id)).where(Repository.user_id == current_user.id)
    ) or 0
    workspace_count = db.scalar(
        select(func.count(Workspace.id)).where(Workspace.user_id == current_user.id)
    ) or 0
    snapshot_count = db.scalar(
        select(func.count(EngineeringHealthSnapshot.id))
        .join(Workspace, EngineeringHealthSnapshot.workspace_id == Workspace.id)
        .where(Workspace.user_id == current_user.id)
    ) or 0

    return templates.TemplateResponse(
        request=request,
        name="pages/profile.html",
        context=_auth_context(
            request,
            "Profile",
            "profile",
            current_user=current_user,
            repo_count=repo_count,
            workspace_count=workspace_count,
            snapshot_count=snapshot_count,
        ),
    )


@router.post("/profile", response_class=HTMLResponse)
def profile_update(
    request: Request,
    username: str = Form(...),
    full_name: str = Form(""),
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    try:
        payload = ProfileUpdateSchema(username=username, full_name=full_name or None)
        updated_user = AuthService(db).update_profile(current_user, payload)
    except (ValidationError, AuthError) as exc:
        error_msg = exc.errors()[0]["msg"] if isinstance(exc, ValidationError) else str(exc)
        return templates.TemplateResponse(
            request=request,
            name="pages/profile.html",
            context=_auth_context(
                request,
                "Profile",
                "profile",
                current_user=current_user,
                error=error_msg,
            ),
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    return templates.TemplateResponse(
        request=request,
        name="pages/profile.html",
        context=_auth_context(
            request,
            "Profile",
            "profile",
            current_user=updated_user,
            success="Profile updated successfully.",
        ),
    )


@router.get("/auth/github/login")
def github_oauth_login(
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Redirect authenticated user to GitHub OAuth authorization."""
    state = create_oauth_state_token(current_user.id)
    try:
        authorize_url = GitHubService(db).get_authorize_url(state=state)
    except GitHubAPIError as exc:
        return RedirectResponse(
            url=f"/repositories?error={quote(str(exc))}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    response = RedirectResponse(url=authorize_url, status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(
        key="github_oauth_state",
        value=state,
        httponly=True,
        samesite="lax",
        max_age=600,
        path="/",
    )
    return response


@router.get("/auth/github/callback")
def github_oauth_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    current_user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    """Handle GitHub OAuth callback, encrypt token, and sync repositories."""
    if error:
        return RedirectResponse(
            url=f"/repositories?error={quote(f'GitHub authorization denied: {error}')}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    if not code or not state:
        return RedirectResponse(
            url=f"/repositories?error={quote('Missing GitHub authorization code or state.')}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    state_user_id = decode_oauth_state_token(state)
    if state_user_id is None:
        return RedirectResponse(
            url=f"/repositories?error={quote('Invalid or expired OAuth state. Please try connecting GitHub again.')}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    user = current_user if (current_user and current_user.id == state_user_id) else UserRepository(db).get_by_id(state_user_id)
    if not user or not user.is_active:
        return RedirectResponse(
            url="/login?next=/repositories",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    gh = GitHubService(db)
    try:
        access_token = gh.exchange_code_for_token(code)
        profile = gh.fetch_github_profile(access_token)
        gh.connect_user_github(user, access_token, profile)
        synced = gh.sync_user_repositories(user)
    except GitHubAPIError as exc:
        db.rollback()
        logger.warning("GitHub OAuth callback failed for user %s: %s", user.id, exc)
        return RedirectResponse(
            url=f"/repositories?error={quote(str(exc))}",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except Exception as exc:
        db.rollback()
        logger.exception("Unexpected error during GitHub OAuth callback for user %s", user.id)
        return RedirectResponse(
            url=f"/repositories?error={quote(f'GitHub connection failed: {exc}')}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    msg = f"Connected GitHub (@{user.github_username}) and synced {synced} repositories."
    response = RedirectResponse(
        url=f"/repositories?success={quote(msg)}",
        status_code=status.HTTP_303_SEE_OTHER,
    )
    _set_session_cookie(response, user)
    response.delete_cookie(key="github_oauth_state", path="/")
    return response


@router.post("/auth/github/disconnect")
def github_oauth_disconnect(
    current_user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    """Disconnect the current GitHub account so the user can connect another account."""
    GitHubService(db).disconnect_user_github(current_user)
    return RedirectResponse(
        url="/repositories?success=Disconnected GitHub account. Click Connect GitHub to choose another account.",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/demo")
@router.post("/demo")
def try_live_demo(db: Session = Depends(get_db)):
    """One-click guest demo mode: sign into a pre-loaded analyzed workspace with no registration."""
    from pathlib import Path
    from sqlalchemy import select
    from app.core.security import hash_password
    from app.models.repository import Repository
    from app.models.workspace import Workspace
    from app.services.health_score_service import HealthScoreService

    demo_email = "demo@aethermind.dev"
    user_repo = UserRepository(db)
    demo_user = user_repo.get_by_email(demo_email)
    if not demo_user:
        demo_user = user_repo.create(
            email=demo_email,
            username="demo_recruiter",
            full_name="Live Demo Reviewer",
            hashed_password=hash_password("DemoPass123!"),
            role="member",
        )

    demo_full_name = "aethermind/demo-fastapi-service"
    repo = db.scalar(
        select(Repository).where(
            Repository.user_id == demo_user.id,
            Repository.full_name == demo_full_name,
        )
    )
    if not repo:
        repo = Repository(
            user_id=demo_user.id,
            name="demo-fastapi-service",
            full_name=demo_full_name,
            owner="aethermind",
            description="Pre-loaded FastAPI microservice workspace for instant live platform evaluation.",
            primary_language="Python",
            default_branch="main",
            stars_count=128,
            forks_count=24,
            open_issues_count=3,
            html_url="https://github.com/KAVATIJOHNSHREYAN/AETHERMIND_FORGE",
        )
        db.add(repo)
        db.commit()
        db.refresh(repo)

    demo_dir = Path("workspaces") / "demo_recruiter" / "demo-fastapi-service"
    if not (demo_dir / "app" / "main.py").exists():
        (demo_dir / "app").mkdir(parents=True, exist_ok=True)
        (demo_dir / "tests").mkdir(parents=True, exist_ok=True)
        (demo_dir / "README.md").write_text(
            "# Demo FastAPI Service\n\nPre-loaded sample microservice for Aethermind Forge live demo.\n",
            encoding="utf-8",
        )
        (demo_dir / "requirements.txt").write_text("fastapi==0.115.0\nuvicorn==0.32.0\npydantic==2.9.0\n", encoding="utf-8")
        (demo_dir / "Dockerfile").write_text("FROM python:3.12-slim\nWORKDIR /app\nCOPY . .\nCMD [\"uvicorn\", \"app.main:app\"]\n", encoding="utf-8")
        (demo_dir / "app" / "main.py").write_text(
            '"""Demo FastAPI application entrypoint."""\nfrom fastapi import FastAPI\nfrom app.auth import verify_token\n\napp = FastAPI(title="Demo Service")\n\n@app.get("/health")\ndef health() -> dict:\n    """Return service health status."""\n    return {"status": "ok"}\n\n@app.get("/items/{item_id}")\ndef get_item(item_id: int, token: str = "") -> dict:\n    """Return an item after token verification."""\n    if not verify_token(token):\n        return {"error": "unauthorized"}\n    return {"item_id": item_id, "status": "active"}\n',
            encoding="utf-8",
        )
        (demo_dir / "app" / "auth.py").write_text(
            '"""Authentication helper module."""\n\ndef verify_token(token: str) -> bool:\n    """Validate bearer token length."""\n    return bool(token and len(token) >= 8)\n',
            encoding="utf-8",
        )
        (demo_dir / "tests" / "test_api.py").write_text(
            '"""Unit tests for Demo FastAPI Service."""\nfrom app.auth import verify_token\n\ndef test_verify_token() -> None:\n    """Verify token validation logic."""\n    assert verify_token("abcdefgh") is True\n    assert verify_token("short") is False\n',
            encoding="utf-8",
        )

    ws = db.scalar(
        select(Workspace).where(
            Workspace.user_id == demo_user.id,
            Workspace.repository_id == repo.id,
        )
    )
    if not ws:
        ws = Workspace(
            user_id=demo_user.id,
            repository_id=repo.id,
            local_path=str(demo_dir.resolve()),
            active_branch="main",
            latest_commit_hash="demo1234",
            latest_commit_message="chore: initialize demo workspace",
            status="ready",
        )
        db.add(ws)
        db.commit()
        db.refresh(ws)

    health_svc = HealthScoreService(db)
    if not health_svc.list_history(ws.id):
        health_svc.compute_snapshot(ws)

    response = RedirectResponse(
        url=f"/workspaces/{ws.id}/health?success={quote('Welcome to Live Demo Mode! Explore the 9-Pillar Radar Chart, Architecture, Security, and AI Copilot.')}",
        status_code=status.HTTP_303_SEE_OTHER,
    )
    _set_session_cookie(response, demo_user)
    return response
