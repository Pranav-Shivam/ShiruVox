from typing import Optional

from app.auth.constant import USERS_TABLE
from app.auth.schema import UserSchema


def _row_to_dict(cols: list[str], row: tuple) -> dict:
    return dict(zip(cols, row))


def _dict_to_user(r: dict) -> UserSchema:
    return UserSchema(
        id=r["id"],
        email=r["email"],
        password_hash=r["password_hash"],
        created_by=r.get("created_by"),
        updated_by=r.get("updated_by"),
        created_at=r.get("created_at"),
        updated_at=r.get("updated_at"),
        deleted_at=r.get("deleted_at"),
    )


class UserRepository:
    def insert(self, client, user: UserSchema) -> UserSchema:
        sql = f"""
            INSERT INTO {USERS_TABLE} (id, email, password_hash, created_by, updated_by)
            VALUES (%s, %s, %s, %s, %s)
        """
        client.execute(sql, [user.id, user.email, user.password_hash, user.created_by, user.updated_by])
        return self.get_by_id(client, user.id)

    def get_by_email(self, client, email: str) -> Optional[UserSchema]:
        sql = f"SELECT * FROM {USERS_TABLE} WHERE email = %s AND deleted_at IS NULL"
        cols, rows = client.fetch(sql, [email])
        if not rows:
            return None
        return _dict_to_user(_row_to_dict(cols, rows[0]))

    def get_by_id(self, client, id: str) -> Optional[UserSchema]:
        sql = f"SELECT * FROM {USERS_TABLE} WHERE id = %s AND deleted_at IS NULL"
        cols, rows = client.fetch(sql, [id])
        if not rows:
            return None
        return _dict_to_user(_row_to_dict(cols, rows[0]))
