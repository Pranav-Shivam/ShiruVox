from typing import Optional

from app.youtube.constant import VIDEO_BLOCKS_TABLE, VIDEOS_TABLE
from app.youtube.schema import VideoBlockSchema, VideoSchema


def _dict_to_video(r: dict) -> VideoSchema:
    return VideoSchema(
        id=r["id"], user_id=r["user_id"], url=r["url"], video_id=r["video_id"], title=r.get("title"),
        status=r["status"], created_by=r.get("created_by"), updated_by=r.get("updated_by"),
        created_at=r.get("created_at"), updated_at=r.get("updated_at"), deleted_at=r.get("deleted_at"),
    )


def _dict_to_video_block(r: dict) -> VideoBlockSchema:
    return VideoBlockSchema(
        id=r["id"], video_id=r["video_id"], block_number=r["block_number"],
        explanation=r["explanation"], key_terms=r["key_terms"],
        start_seconds=float(r["start_seconds"]) if r.get("start_seconds") is not None else None,
        end_seconds=float(r["end_seconds"]) if r.get("end_seconds") is not None else None,
        created_at=r.get("created_at"), updated_at=r.get("updated_at"),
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


class VideoBlockRepository:
    def list_by_video(self, client, video_id: str) -> list[VideoBlockSchema]:
        cols, rows = client.fetch(
            f"SELECT * FROM {VIDEO_BLOCKS_TABLE} WHERE video_id = %s ORDER BY block_number ASC",
            [video_id],
        )
        return [_dict_to_video_block(dict(zip(cols, row))) for row in rows]

    def insert_many(self, client, blocks: list[VideoBlockSchema]) -> None:
        for b in blocks:
            client.execute(
                f"""INSERT INTO {VIDEO_BLOCKS_TABLE}
                        (id, video_id, block_number, start_seconds, end_seconds, explanation, key_terms)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (video_id, block_number) DO NOTHING""",
                [b.id, b.video_id, b.block_number, b.start_seconds, b.end_seconds, b.explanation, b.key_terms],
            )

    def delete_by_video(self, client, video_id: str) -> None:
        client.execute(f"DELETE FROM {VIDEO_BLOCKS_TABLE} WHERE video_id = %s", [video_id])
