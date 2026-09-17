from typing import Optional
from urllib.parse import parse_qs, urlparse

from youtube_transcript_api import YouTubeTranscriptApi

from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.vectorstore.store import VectorStore
from app.youtube.repository import VideoRepository
from app.youtube.schema import VideoSchema
from core.utils.api_status_mapping import not_found
from core.utils.id import generate_id
from core.utils.tables import CHUNKS_TABLE, CONVERSATIONS_TABLE, MESSAGES_TABLE, NOTES_TABLE


def _extract_video_id(url: str) -> str:
    parsed = urlparse(url)
    if parsed.hostname in ("youtu.be",):
        return parsed.path.lstrip("/")
    query = parse_qs(parsed.query)
    if "v" in query:
        return query["v"][0]
    raise ValueError(f"Could not extract a video id from URL: {url}")


def _group_into_windows(snippets, window_seconds: float = 60) -> list[tuple[float, str]]:
    windows: list[tuple[float, str]] = []
    current_texts: list[str] = []
    window_start = None
    for snippet in snippets:
        if window_start is None:
            window_start = snippet.start
        if snippet.start - window_start >= window_seconds and current_texts:
            windows.append((window_start, " ".join(current_texts)))
            current_texts = []
            window_start = snippet.start
        current_texts.append(snippet.text)
    if current_texts:
        windows.append((window_start, " ".join(current_texts)))
    return windows


class YouTubeService:
    def __init__(self) -> None:
        self._videos = VideoRepository()
        self._chunks = ChunkRepository()

    def ingest_url(self, client, user_id: str, url: str) -> VideoSchema:
        try:
            video_id = _extract_video_id(url)
        except Exception:
            # A malformed URL must still produce a terminal "failed" row,
            # never an unhandled exception with no row created at all.
            video = self._videos.insert(
                client, VideoSchema(id=generate_id(), user_id=user_id, url=url, video_id="", status="failed")
            )
            return video

        video = self._videos.insert(
            client, VideoSchema(id=generate_id(), user_id=user_id, url=url, video_id=video_id)
        )

        try:
            transcript = YouTubeTranscriptApi().fetch(video_id)
            windows = _group_into_windows(list(transcript))
        except Exception:
            self._videos.update_status(client, video.id, "failed")
            return self._videos.get_by_id(client, video.id)

        if not windows:
            # An empty transcript is a failed ingestion, not a silent
            # "ready" with 0 findable chunks.
            self._videos.update_status(client, video.id, "failed")
            return self._videos.get_by_id(client, video.id)

        chunk_ids: list[str] = []
        try:
            chunks, chunk_texts, chunk_metadatas = [], [], []
            for position, (start_seconds, text) in enumerate(windows):
                chunk = ChunkSchema(
                    id=generate_id(), source_type="video", source_id=video.id,
                    position=position, timestamp_seconds=start_seconds, text=text,
                )
                chunks.append(chunk)
                chunk_ids.append(chunk.id)
                chunk_texts.append(text)
                chunk_metadatas.append({"timestamp_seconds": start_seconds})

            self._chunks.insert_many(client, chunks)
            VectorStore(source_id=f"video_{video.id}").add(
                ids=chunk_ids, documents=chunk_texts, metadatas=chunk_metadatas
            )
        except Exception:
            self._cleanup_orphaned_chunks(client, video.id, chunk_ids)
            self._videos.update_status(client, video.id, "failed")
            return self._videos.get_by_id(client, video.id)

        self._videos.update_status(client, video.id, "ready")
        return self._videos.get_by_id(client, video.id)

    def delete_video(self, client, user_id: str, video_id: str) -> VideoSchema:
        video = self._videos.get_by_id(client, video_id)
        if video is None or video.user_id != user_id:
            raise not_found("Video not found.")

        cols, rows = client.fetch(
            f"SELECT id FROM {CHUNKS_TABLE} WHERE source_type='video' AND source_id=%s",
            [video_id],
        )
        chunk_ids = [row[0] for row in rows]
        client.execute(f"DELETE FROM {CHUNKS_TABLE} WHERE source_type='video' AND source_id=%s", [video_id])
        if chunk_ids:
            try:
                VectorStore(source_id=f"video_{video_id}").delete(ids=chunk_ids)
            except Exception:
                pass

        _, conversation_rows = client.fetch(
            f"SELECT id FROM {CONVERSATIONS_TABLE} WHERE source_type='video' AND source_id=%s",
            [video_id],
        )
        for (conversation_id,) in conversation_rows:
            client.execute(f"DELETE FROM {MESSAGES_TABLE} WHERE conversation_id=%s", [conversation_id])
        client.execute(f"DELETE FROM {CONVERSATIONS_TABLE} WHERE source_type='video' AND source_id=%s", [video_id])

        client.execute(f"DELETE FROM {NOTES_TABLE} WHERE source_type='video' AND source_id=%s", [video_id])

        self._videos.soft_delete(client, video_id)
        return video

    def _cleanup_orphaned_chunks(self, client, video_id: str, chunk_ids: Optional[list[str]] = None) -> None:
        try:
            client.execute(
                "DELETE FROM public.shiruvox_chunks WHERE source_type='video' AND source_id=%s",
                [video_id],
            )
        except Exception:
            pass
        if chunk_ids:
            try:
                VectorStore(source_id=f"video_{video_id}").delete(ids=chunk_ids)
            except Exception:
                pass
