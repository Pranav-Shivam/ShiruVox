from typing import Optional

from app.auth.helper import generate_id, hash_password, verify_password
from app.auth.repository import UserRepository
from app.auth.schema import UserSchema
from core.security import create_access_token


class UserService:
    def __init__(self) -> None:
        self._repo = UserRepository()

    def register(self, client, email: str, password: str) -> UserSchema:
        if self._repo.get_by_email(client, email) is not None:
            raise ValueError(f"Email already registered: {email}")
        user = UserSchema(
            id=generate_id(),
            email=email,
            password_hash=hash_password(password),
            created_by="system",
            updated_by="system",
        )
        return self._repo.insert(client, user)

    def login(self, client, email: str, password: str) -> Optional[str]:
        user = self._repo.get_by_email(client, email)
        if user is None or not verify_password(password, user.password_hash):
            return None
        return create_access_token({"sub": user.id, "email": user.email})

    def get_current_user(self, client, user_id: str) -> Optional[UserSchema]:
        return self._repo.get_by_id(client, user_id)
