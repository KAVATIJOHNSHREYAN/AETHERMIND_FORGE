import base64
from datetime import datetime, timedelta, timezone
import hashlib
import secrets
import bcrypt
from cryptography.fernet import Fernet, InvalidToken
from jose import JWTError, jwt

from app.core.config import get_settings


def hash_password(password: str) -> str:
    """Hash a plain-text password using bcrypt (safely bounded to 72 UTF-8 bytes)."""
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8")[:72], salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain-text password against a bcrypt hash."""
    return bcrypt.checkpw(
        plain_password.encode("utf-8")[:72],
        hashed_password.encode("utf-8"),
    )


def create_access_token(subject: str, role: str = "member") -> str:
    """Create a signed JWT access token."""
    settings = get_settings()
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    payload = {
        "sub": subject,
        "role": role,
        "exp": expire,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict | None:
    """Decode and validate a JWT access token; return payload or None."""
    settings = get_settings()
    try:
        return jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except JWTError:
        return None


def generate_verification_token() -> str:
    """Generate a URL-safe email verification placeholder token."""
    return secrets.token_urlsafe(32)


def create_oauth_state_token(user_id: int) -> str:
    """Create a short-lived signed JWT state token for OAuth CSRF & host-safe user binding."""
    settings = get_settings()
    expire = datetime.now(timezone.utc) + timedelta(minutes=10)
    payload = {
        "uid": user_id,
        "nonce": secrets.token_urlsafe(12),
        "purpose": "github_oauth",
        "exp": expire,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_oauth_state_token(token: str) -> int | None:
    """Validate a signed OAuth state token and return the bound user_id, or None."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
        if payload.get("purpose") != "github_oauth":
            return None
        return int(payload["uid"])
    except (JWTError, KeyError, TypeError, ValueError):
        return None


def _get_fernet() -> Fernet:
    """Derive a deterministic Fernet key from SECRET_KEY."""
    settings = get_settings()
    digest = hashlib.sha256(settings.SECRET_KEY.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_token(plain_token: str) -> str:
    """Encrypt a sensitive OAuth access token for database storage."""
    return _get_fernet().encrypt(plain_token.encode("utf-8")).decode("utf-8")


def decrypt_token(encrypted_token: str) -> str | None:
    """Decrypt a stored OAuth access token; return None if invalid."""
    try:
        return _get_fernet().decrypt(encrypted_token.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return None


def create_share_token(workspace_id: int) -> str:
    """Create a 30-day signed JWT token for read-only public engineering report sharing."""
    settings = get_settings()
    expire = datetime.now(timezone.utc) + timedelta(days=30)
    payload = {
        "wid": workspace_id,
        "purpose": "public_report",
        "exp": expire,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_share_token(token: str) -> int | None:
    """Validate a public report share token and return workspace_id, or None."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
        if payload.get("purpose") != "public_report":
            return None
        return int(payload["wid"])
    except (JWTError, KeyError, TypeError, ValueError):
        return None
