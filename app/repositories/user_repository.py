from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User


class UserRepository:
    """Data access layer for User persistence."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, user_id: int) -> User | None:
        return self.db.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email.lower().strip())
        return self.db.scalar(stmt)

    def get_by_username(self, username: str) -> User | None:
        stmt = select(User).where(User.username == username.strip())
        return self.db.scalar(stmt)

    def create(
        self,
        *,
        email: str,
        username: str,
        full_name: str | None,
        hashed_password: str,
        verification_token: str | None = None,
        role: str = "member",
    ) -> User:
        user = User(
            email=email.lower().strip(),
            username=username.strip(),
            full_name=full_name.strip() if full_name else None,
            hashed_password=hashed_password,
            verification_token=verification_token,
            role=role,
        )
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user

    def update_profile(self, user: User, *, full_name: str | None, username: str) -> User:
        user.full_name = full_name.strip() if full_name else None
        user.username = username.strip()
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user

    def mark_verified(self, user: User) -> User:
        user.is_verified = True
        user.verification_token = None
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user
