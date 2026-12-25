from sqlalchemy.orm import Session

from app.core.security import (
    generate_verification_token,
    hash_password,
    verify_password,
)
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.auth import ProfileUpdateSchema, UserLoginSchema, UserRegisterSchema


class AuthError(Exception):
    """Domain exception for authentication and registration failures."""


class AuthService:
    """Business logic for user registration, authentication, and profile updates."""

    def __init__(self, db: Session) -> None:
        self.repo = UserRepository(db)

    def register_user(self, data: UserRegisterSchema) -> User:
        if self.repo.get_by_email(data.email):
            raise AuthError("An account with this email already exists.")
        if self.repo.get_by_username(data.username):
            raise AuthError("This username is already taken.")

        hashed = hash_password(data.password)
        token = generate_verification_token()
        return self.repo.create(
            email=data.email,
            username=data.username,
            full_name=data.full_name,
            hashed_password=hashed,
            verification_token=token,
        )

    def authenticate_user(self, data: UserLoginSchema) -> User:
        identifier = data.email.strip()
        user = self.repo.get_by_email(identifier) or self.repo.get_by_username(identifier)
        if not user or not verify_password(data.password, user.hashed_password):
            raise AuthError("Invalid email or password.")
        if not user.is_active:
            raise AuthError("This account is currently inactive.")
        return user

    def update_profile(self, user: User, data: ProfileUpdateSchema) -> User:
        existing = self.repo.get_by_username(data.username)
        if existing and existing.id != user.id:
            raise AuthError("This username is already taken.")
        return self.repo.update_profile(
            user,
            full_name=data.full_name,
            username=data.username,
        )
