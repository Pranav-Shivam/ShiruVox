from typing import Optional

from app.audio.constant import AUDIO_TABLE
from app.audio.schema import AudioSchema


def _row_to_dict(cols: list[str], row: tuple) -> dict:
    return dict(zip(cols, row))


def _dict_to_audio(r: dict) -> AudioSchema:
    return AudioSchema(
        id=r["id"], user_id=r["user_id"], filename=r["filename"],
        storage_path=r.get("storage_path"), duration_seconds=r.get("duration_seconds"),
        status=r["status"], created_by=r.get("created_by"), updated_by=r.get("updated_by"),
        created_at=r.get("created_at"), updated_at=r.get("updated_at"), deleted_at=r.get("deleted_at"),
    )


class AudioRepository:
    def insert(self, client, audio: AudioSchema) -> AudioSchema:
        client.execute(
            f"""INSERT INTO {AUDIO_TABLE}
                (id, user_id, filename, status, storage_path, duration_seconds, created_by, updated_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            [audio.id, audio.user_id, audio.filename, audio.status, audio.storage_path,
             audio.duration_seconds, audio.created_by, audio.updated_by],
        )
        return self.get_by_id(client, audio.id)

    def get_by_id(self, client, id: str) -> Optional[AudioSchema]:
        sql = f"SELECT * FROM {AUDIO_TABLE} WHERE id = %s AND deleted_at IS NULL"
        cols, rows = client.fetch(sql, [id])
        if not rows:
            return None
        return _dict_to_audio(_row_to_dict(cols, rows[0]))

    def list_by_user(self, client, user_id: str) -> list[AudioSchema]:
        sql = f"SELECT * FROM {AUDIO_TABLE} WHERE user_id = %s AND deleted_at IS NULL ORDER BY created_at DESC"
        cols, rows = client.fetch(sql, [user_id])
        return [_dict_to_audio(_row_to_dict(cols, row)) for row in rows]

    def update_status(self, client, id: str, status: str, duration_seconds: Optional[float] = None) -> None:
        client.execute(
            f"UPDATE {AUDIO_TABLE} SET status = %s, duration_seconds = COALESCE(%s, duration_seconds), "
            "updated_at = now() WHERE id = %s",
            [status, duration_seconds, id],
        )

    def update_storage_path(self, client, id: str, storage_path: str) -> None:
        client.execute(
            f"UPDATE {AUDIO_TABLE} SET storage_path = %s, updated_at = now() WHERE id = %s",
            [storage_path, id],
        )

    def soft_delete(self, client, id: str) -> None:
        client.execute(
            f"UPDATE {AUDIO_TABLE} SET deleted_at = now(), updated_at = now() WHERE id = %s",
            [id],
        )
