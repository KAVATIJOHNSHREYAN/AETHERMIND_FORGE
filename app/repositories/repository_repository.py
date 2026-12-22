from datetime import datetime
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.repository import Repository


class RepositoryRepository:
    """Data access layer for GitHub Repository persistence and search."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def upsert_from_github(self, user_id: int, repo_data: dict) -> Repository:
        """Insert or update a repository by full_name to prevent duplicates."""
        full_name = repo_data["full_name"]
        existing = self.db.scalar(
            select(Repository).where(Repository.full_name == full_name)
        )

        pushed_at_raw = repo_data.get("pushed_at")
        pushed_at = (
            datetime.fromisoformat(pushed_at_raw.replace("Z", "+00:00"))
            if pushed_at_raw
            else None
        )

        if existing:
            existing.user_id = user_id
            existing.github_repo_id = repo_data.get("id")
            existing.owner = repo_data["owner"]["login"]
            existing.name = repo_data["name"]
            existing.description = repo_data.get("description")
            existing.html_url = repo_data.get("html_url")
            existing.default_branch = repo_data.get("default_branch") or "main"
            existing.primary_language = repo_data.get("language")
            existing.stars_count = repo_data.get("stargazers_count", 0)
            existing.forks_count = repo_data.get("forks_count", 0)
            existing.open_issues_count = repo_data.get("open_issues_count", 0)
            existing.is_private = bool(repo_data.get("private", False))
            existing.pushed_at = pushed_at
            self.db.add(existing)
            self.db.commit()
            self.db.refresh(existing)
            return existing

        repo = Repository(
            user_id=user_id,
            github_repo_id=repo_data.get("id"),
            owner=repo_data["owner"]["login"],
            name=repo_data["name"],
            full_name=full_name,
            description=repo_data.get("description"),
            html_url=repo_data.get("html_url"),
            default_branch=repo_data.get("default_branch") or "main",
            primary_language=repo_data.get("language"),
            stars_count=repo_data.get("stargazers_count", 0),
            forks_count=repo_data.get("forks_count", 0),
            open_issues_count=repo_data.get("open_issues_count", 0),
            is_private=bool(repo_data.get("private", False)),
            pushed_at=pushed_at,
        )
        self.db.add(repo)
        self.db.commit()
        self.db.refresh(repo)
        return repo

    def list_for_user(
        self,
        user_id: int,
        *,
        search: str = "",
        page: int = 1,
        per_page: int = 9,
    ) -> tuple[list[Repository], int]:
        """Return paginated repositories for a user and total count."""
        base_stmt = select(Repository).where(Repository.user_id == user_id)
        if search.strip():
            term = f"%{search.strip()}%"
            base_stmt = base_stmt.where(
                or_(
                    Repository.name.ilike(term),
                    Repository.full_name.ilike(term),
                    Repository.description.ilike(term),
                    Repository.primary_language.ilike(term),
                )
            )

        total = self.db.scalar(
            select(func.count()).select_from(base_stmt.subquery())
        ) or 0

        offset = (max(page, 1) - 1) * per_page
        items = list(
            self.db.scalars(
                base_stmt.order_by(Repository.stars_count.desc(), Repository.name.asc())
                .offset(offset)
                .limit(per_page)
            ).all()
        )
        return items, total
