from urllib.parse import urlencode
import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decrypt_token, encrypt_token
from app.models.user import User
from app.repositories.repository_repository import RepositoryRepository
from app.utils.logger import get_logger

logger = get_logger(__name__)


class GitHubAPIError(Exception):
    """Raised when GitHub OAuth or API requests fail."""


class GitHubService:
    """Handles GitHub OAuth token exchange, profile fetch, and repository sync."""

    OAUTH_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
    OAUTH_TOKEN_URL = "https://github.com/login/oauth/access_token"
    API_BASE_URL = "https://api.github.com"

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo_store = RepositoryRepository(db)

    def get_authorize_url(self, state: str) -> str:
        settings = get_settings()
        if not settings.GITHUB_CLIENT_ID:
            raise GitHubAPIError("GitHub OAuth is not configured (missing GITHUB_CLIENT_ID).")
        redirect_uri = settings.GITHUB_REDIRECT_URI.strip()
        params = urlencode(
            {
                "client_id": settings.GITHUB_CLIENT_ID.strip(),
                "redirect_uri": redirect_uri,
                "scope": "read:user repo",
                "state": state,
                "prompt": "select_account",
            }
        )
        url = f"{self.OAUTH_AUTHORIZE_URL}?{params}"
        logger.info("GitHub OAuth authorize: client_id=%s... redirect_uri=%s", settings.GITHUB_CLIENT_ID[:6], redirect_uri)
        return url

    def exchange_code_for_token(self, code: str) -> str:
        settings = get_settings()
        if not settings.GITHUB_CLIENT_ID or not settings.GITHUB_CLIENT_SECRET:
            raise GitHubAPIError("GitHub OAuth credentials are not configured.")

        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(
                    self.OAUTH_TOKEN_URL,
                    headers={"Accept": "application/json"},
                    data={
                        "client_id": settings.GITHUB_CLIENT_ID,
                        "client_secret": settings.GITHUB_CLIENT_SECRET,
                        "code": code,
                        "redirect_uri": settings.GITHUB_REDIRECT_URI,
                    },
                )
        except httpx.HTTPError as exc:
            raise GitHubAPIError(f"Network error contacting GitHub: {exc}") from exc

        if resp.status_code != 200:
            raise GitHubAPIError("Failed to exchange GitHub authorization code.")

        data = resp.json()
        if "error" in data or "access_token" not in data:
            raise GitHubAPIError(data.get("error_description", "Invalid GitHub OAuth response."))
        return data["access_token"]

    def fetch_github_profile(self, access_token: str) -> dict:
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.get(
                    f"{self.API_BASE_URL}/user",
                    headers={
                        "Authorization": f"Bearer {access_token}",
                        "Accept": "application/vnd.github+json",
                    },
                )
        except httpx.HTTPError as exc:
            raise GitHubAPIError(f"Network error fetching GitHub profile: {exc}") from exc

        if resp.status_code == 401:
            raise GitHubAPIError("GitHub token expired or revoked. Please reconnect GitHub.")
        if resp.status_code == 403:
            raise GitHubAPIError("GitHub API rate limit or permission error.")
        if resp.status_code != 200:
            raise GitHubAPIError("Unable to retrieve GitHub profile.")
        return resp.json()

    def connect_user_github(self, user: User, access_token: str, profile: dict) -> User:
        from sqlalchemy import delete, select
        from app.models.repository import Repository

        gh_id = str(profile["id"])
        existing_owner = self.db.scalar(
            select(User).where(User.github_id == gh_id, User.id != user.id)
        )
        if existing_owner:
            existing_owner.github_id = None
            existing_owner.github_username = None
            existing_owner.avatar_url = None
            existing_owner.github_token_encrypted = None
            self.db.add(existing_owner)
            self.db.flush()

        # If switching to a different GitHub account, clear old account's synced repos
        if user.github_id and user.github_id != gh_id:
            self.db.execute(delete(Repository).where(Repository.user_id == user.id))

        user.github_id = gh_id
        user.github_username = profile.get("login")
        user.avatar_url = profile.get("avatar_url")
        user.github_token_encrypted = encrypt_token(access_token)
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user

    def disconnect_user_github(self, user: User) -> User:
        from sqlalchemy import delete
        from app.models.repository import Repository

        self.db.execute(delete(Repository).where(Repository.user_id == user.id))
        user.github_id = None
        user.github_username = None
        user.avatar_url = None
        user.github_token_encrypted = None
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user

    def sync_user_repositories(self, user: User) -> int:
        if not user.github_token_encrypted:
            raise GitHubAPIError("GitHub account is not connected.")

        token = decrypt_token(user.github_token_encrypted)
        if not token:
            raise GitHubAPIError("Stored GitHub token could not be decrypted. Please reconnect.")

        try:
            with httpx.Client(timeout=20.0) as client:
                resp = client.get(
                    f"{self.API_BASE_URL}/user/repos",
                    params={"sort": "updated", "per_page": 50, "type": "owner"},
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Accept": "application/vnd.github+json",
                    },
                )
        except httpx.HTTPError as exc:
            raise GitHubAPIError(f"Network error syncing repositories: {exc}") from exc

        if resp.status_code == 401:
            raise GitHubAPIError("GitHub token expired or revoked. Please reconnect GitHub.")
        if resp.status_code == 403:
            raise GitHubAPIError("GitHub API rate limit exceeded. Try again later.")
        if resp.status_code != 200:
            raise GitHubAPIError("Failed to fetch repositories from GitHub.")

        repos = resp.json()
        # Remove repositories from previously connected GitHub accounts for this user
        if user.github_username:
            from sqlalchemy import delete, func
            from app.models.repository import Repository

            self.db.execute(
                delete(Repository).where(
                    Repository.user_id == user.id,
                    func.lower(Repository.owner) != user.github_username.lower(),
                )
            )
            self.db.commit()

        synced_count = 0
        for repo_data in repos:
            self.repo_store.upsert_from_github(user.id, repo_data)
            synced_count += 1
        return synced_count
