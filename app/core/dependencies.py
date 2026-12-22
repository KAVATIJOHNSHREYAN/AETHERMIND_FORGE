from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.user import User
from app.repositories.user_repository import UserRepository


def get_current_user_optional(
    request: Request,
    db: Session = Depends(get_db),
) -> User | None:
    """Return the authenticated User from the HTTP-only JWT cookie, or None."""
    settings = get_settings()
    token = request.cookies.get(settings.COOKIE_NAME)
    if not token:
        return None

    payload = decode_access_token(token)
    if not payload or "sub" not in payload:
        return None

    try:
        user_id = int(payload["sub"])
    except (TypeError, ValueError):
        return None

    user = UserRepository(db).get_by_id(user_id)
    if not user or not user.is_active:
        return None
    return user


def require_authenticated_user(
    request: Request,
    current_user: User | None = Depends(get_current_user_optional),
) -> User:
    """Require an authenticated user; redirect HTML requests to /login."""
    if current_user is None:
        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            detail="Authentication required",
            headers={"Location": f"/login?next={request.url.path}"},
        )
    return current_user
