from typing import Optional

from app.youtube.constant import VIDEOS_TABLE
from app.youtube.schema import VideoSchema


def _dict_to_video(r: dict) -> VideoSchema:
    return VideoSchema(
        id=r["id"], user_id=r["user_id"], url=r["url"], video_id=r["video_id"], title=r.get("title"),
        status=r["status"], created_by=r.get("created_by"), updated_by=r.get("updated_by"),
        created_at=r.get("created_at"), updated_at=r.get("updated_at"), deleted_at=r.get("deleted_at"),
    )


class VideoRepository:
    def insert(self, client, video: VideoSchema) -> VideoSchema:
        client.execute(
            f"""INSERT INTO {VIDEOS_TABLE} (id, user_id, url, video_id, title, status, created_by, updated_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            [video.id, video.user_id, video.url, video.video_id, video.title, video.status,
             video.created_by, video.updated_by],
        )
        return self.get_by_id(client, video.id)

    def get_by_id(self, client, id: str) -> Optional[VideoSchema]:
        cols, rows = client.fetch(f"SELECT * FROM {VIDEOS_TABLE} WHERE id = %s AND deleted_at IS NULL", [id])
        if not rows:
            return None
        return _dict_to_video(dict(zip(cols, rows[0])))

    def list_by_user(self, client, user_id: str) -> list[VideoSchema]:
        cols, rows = client.fetch(
            f"SELECT * FROM {VIDEOS_TABLE} WHERE user_id = %s AND deleted_at IS NULL ORDER BY created_at DESC",
            [user_id],
        )
        return [_dict_to_video(dict(zip(cols, row))) for row in rows]

    def update_status(self, client, id: str, status: str, title: Optional[str] = None) -> None:
        client.execute(
            f"UPDATE {VIDEOS_TABLE} SET status = %s, title = COALESCE(%s, title), updated_at = now() WHERE id = %s",
            [status, title, id],
        )

    def soft_delete(self, client, id: str) -> None:
        client.execute(
            f"UPDATE {VIDEOS_TABLE} SET deleted_at = now(), updated_at = now() WHERE id = %s",
            [id],
        )
