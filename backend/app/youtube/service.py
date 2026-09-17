import asyncio
import os
import shutil
import tempfile
import wave
from typing import Optional
from urllib.parse import parse_qs, urlparse

import yt_dlp
from youtube_transcript_api import YouTubeTranscriptApi

from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.vectorstore.store import VectorStore
from app.voice.stt_client import STTClient
from app.youtube.repository import VideoRepository
from app.youtube.schema import VideoSchema
from core.config.settings import get_settings
from core.logging import get_logger
from core.utils.api_status_mapping import not_found
from core.utils.id import generate_id
from core.utils.tables import CHUNKS_TABLE, CONVERSATIONS_TABLE, MESSAGES_TABLE, NOTES_TABLE

log = get_logger(__name__)

# Must match _group_into_windows' window_seconds=60 convention, so caption-based
# and Whisper-fallback ingestion produce the same chunk granularity.
_WHISPER_WINDOW_SECONDS = 60
_WHISPER_SAMPLE_RATE = 16000
_WHISPER_BYTES_PER_WINDOW = _WHISPER_SAMPLE_RATE * 2 * _WHISPER_WINDOW_SECONDS  # 16kHz * 2 bytes/sample * 60s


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

        return self._process_and_index(client, video)

    def refresh_video(self, client, user_id: str, video_id: str) -> VideoSchema:
        video = self._videos.get_by_id(client, video_id)
        if video is None or video.user_id != user_id:
            raise not_found("Video not found.")

        self._delete_chunks(client, video_id)

        self._videos.update_status(client, video_id, "processing")
        video = self._videos.get_by_id(client, video_id)

        return self._process_and_index(client, video)

    def _process_and_index(self, client, video: VideoSchema) -> VideoSchema:
        video_id = video.video_id
        try:
            transcript = YouTubeTranscriptApi().fetch(video_id)
            windows = _group_into_windows(list(transcript))
        except Exception as exc:
            settings = get_settings()
            if not settings.youtube_whisper_fallback_enabled:
                self._videos.update_status(client, video.id, "failed")
                return self._videos.get_by_id(client, video.id)

            log.warning(
                "Captions unavailable for video {} ({}); falling back to Whisper transcription.",
                video_id, exc,
            )
            try:
                windows = self._whisper_fallback_windows(video_id)
            except Exception as fallback_exc:
                log.warning("Whisper fallback failed for video {}: {}", video_id, fallback_exc)
                self._videos.update_status(client, video.id, "failed")
                return self._videos.get_by_id(client, video.id)
            log.info("Whisper fallback succeeded for video {} with {} chunks.", video_id, len(windows))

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

        self._delete_chunks(client, video_id)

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

    def _whisper_fallback_windows(self, video_id: str) -> list[tuple[float, str]]:
        """Download the video's audio and transcribe it locally via the STT
        service, in 60-second windows, matching _group_into_windows' return
        shape so ingest_url needs no further changes downstream.

        Raises VoiceServiceError if the STT service is unreachable/errors,
        or any yt-dlp/ffmpeg failure as-is - the caller decides how to
        handle a total fallback failure.
        """
        tmp_dir = tempfile.mkdtemp(prefix="shiruvox_yt_")
        try:
            wav_path = os.path.join(tmp_dir, f"{video_id}.wav")
            ydl_opts = {
                "format": "bestaudio/best",
                "outtmpl": os.path.join(tmp_dir, f"{video_id}.%(ext)s"),
                "postprocessors": [
                    {
                        "key": "FFmpegExtractAudio",
                        "preferredcodec": "wav",
                    }
                ],
                # Force mono, 16kHz PCM16 output so the raw frames we read
                # below match what the STT service's /transcribe endpoint
                # expects (np.frombuffer(..., dtype=np.int16) with no
                # resampling on its side).
                "postprocessor_args": {
                    "ffmpeg": ["-ar", str(_WHISPER_SAMPLE_RATE), "-ac", "1"],
                },
                "quiet": True,
                "no_warnings": True,
                "noprogress": True,
                "noplaylist": True,
            }
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([f"https://www.youtube.com/watch?v={video_id}"])

            if not os.path.exists(wav_path):
                raise RuntimeError(f"yt-dlp did not produce the expected WAV file at {wav_path}")

            with wave.open(wav_path, "rb") as wav_file:
                if wav_file.getframerate() != _WHISPER_SAMPLE_RATE or wav_file.getnchannels() != 1:
                    raise RuntimeError(
                        "Extracted audio is not 16kHz mono "
                        f"(got {wav_file.getframerate()}Hz, {wav_file.getnchannels()} channel(s)); "
                        "fix the ffmpeg postprocessor args rather than resampling here."
                    )
                pcm16 = wav_file.readframes(wav_file.getnframes())
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

        settings = get_settings()
        stt_client = STTClient(settings.stt_service_url)

        windows: list[tuple[float, str]] = []
        for index in range(0, len(pcm16), _WHISPER_BYTES_PER_WINDOW):
            chunk_bytes = pcm16[index : index + _WHISPER_BYTES_PER_WINDOW]
            if not chunk_bytes:
                continue
            text = asyncio.run(stt_client.transcribe(chunk_bytes, sample_rate=_WHISPER_SAMPLE_RATE))
            if text and text.strip():
                chunk_index = index // _WHISPER_BYTES_PER_WINDOW
                windows.append((chunk_index * float(_WHISPER_WINDOW_SECONDS), text))
        return windows

    def _delete_chunks(self, client, video_id: str) -> None:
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
