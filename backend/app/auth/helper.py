import bcrypt

from app.auth.constant import ALLOWED_SORT_COLUMNS, DEFAULT_SORT_COLUMN
from core.utils.id import generate_id

__all__ = ["generate_id", "safe_sort_column", "hash_password", "verify_password"]


def safe_sort_column(sort_by: str) -> str:
    col = sort_by.upper()
    return col if col in ALLOWED_SORT_COLUMNS else DEFAULT_SORT_COLUMN


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
