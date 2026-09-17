import uuid
from unittest.mock import patch

from app.vectorstore.store import VectorStore
from app.youtube.repository import VideoRepository
from app.youtube.service import YouTubeService, _extract_video_id, _group_into_windows
from core.db import get_db_client
from migrations.apply import apply_all


class _FakeSnippet:
    def __init__(self, start: float, text: str) -> None:
        self.start = start
        self.text = text


def test_extract_video_id_from_watch_url():
    assert _extract_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"


def test_extract_video_id_from_short_url():
    assert _extract_video_id("https://youtu.be/dQw4w9WgXcQ") == "dQw4w9WgXcQ"


def test_group_into_windows_splits_on_60_seconds():
    snippets = [_FakeSnippet(0, "hello"), _FakeSnippet(30, "world"), _FakeSnippet(65, "next window")]

    windows = _group_into_windows(snippets, window_seconds=60)

    assert len(windows) == 2
    assert windows[0] == (0, "hello world")
    assert windows[1] == (65, "next window")


def test_ingest_url_marks_failed_on_malformed_url_with_no_video_id():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]

    video = YouTubeService().ingest_url(client, user_id, "https://example.com/not-a-video")

    # a URL that _extract_video_id can't parse must never raise unhandled and
    # must still result in a terminal "failed" row, not no row at all.
    assert video.status == "failed"

    fetched = VideoRepository().get_by_id(client, video.id)
    assert fetched.status == "failed"


def test_ingest_url_marks_failed_on_empty_transcript():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]

    with patch(
        "app.youtube.service.YouTubeTranscriptApi.fetch",
        return_value=[],
    ):
        video = YouTubeService().ingest_url(client, user_id, "https://youtu.be/dQw4w9WgXcQ")

    # an empty transcript produces zero chunks and must be "failed", not a
    # silent "ready" that will never be findable by search.
    assert video.status == "failed"

    fetched = VideoRepository().get_by_id(client, video.id)
    assert fetched.status == "failed"


def test_ingest_url_marks_failed_on_transcript_fetch_error():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]

    with patch(
        "app.youtube.service.YouTubeTranscriptApi.fetch",
        side_effect=RuntimeError("transcript unavailable"),
    ):
        video = YouTubeService().ingest_url(client, user_id, "https://youtu.be/dQw4w9WgXcQ")

    assert video.status == "failed"

    fetched = VideoRepository().get_by_id(client, video.id)
    assert fetched.status == "failed"


def test_ingest_url_marks_failed_and_cleans_up_chunks_when_embedding_fails():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    snippets = [_FakeSnippet(0, "hello"), _FakeSnippet(65, "next window")]

    with patch(
        "app.youtube.service.YouTubeTranscriptApi.fetch",
        return_value=snippets,
    ), patch(
        "app.youtube.service.VectorStore.add",
        side_effect=RuntimeError("embedding backend unavailable"),
    ):
        video = YouTubeService().ingest_url(client, user_id, "https://youtu.be/dQw4w9WgXcQ")

    # no exception propagated, and the video is not left stuck at "pending"
    assert video.status == "failed"

    fetched = VideoRepository().get_by_id(client, video.id)
    assert fetched.status == "failed"

    # chunks that were inserted before the embed failure must not remain orphaned
    _, rows = client.fetch(
        "SELECT id FROM public.shiruvox_chunks WHERE source_type='video' AND source_id=%s",
        [video.id],
    )
    assert rows == []


def test_ingest_url_cleanup_removes_chroma_vectors_on_embedding_failure():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    snippets = [_FakeSnippet(0, "hello"), _FakeSnippet(65, "next window")]

    original_add = VectorStore.add

    def add_then_fail(self, ids, documents, metadatas=None):
        # simulate VectorStore.add partially succeeding (vectors really get
        # written to Chroma) before a later failure is raised.
        original_add(self, ids, documents, metadatas)
        raise RuntimeError("embedding backend unavailable after partial add")

    with patch(
        "app.youtube.service.YouTubeTranscriptApi.fetch",
        return_value=snippets,
    ), patch(
        "app.youtube.service.VectorStore.add",
        add_then_fail,
    ):
        video = YouTubeService().ingest_url(client, user_id, "https://youtu.be/dQw4w9WgXcQ")

    assert video.status == "failed"

    _, rows = client.fetch(
        "SELECT id FROM public.shiruvox_chunks WHERE source_type='video' AND source_id=%s",
        [video.id],
    )
    assert rows == []

    # the vectors that the partially-successful add() wrote to Chroma must
    # also be gone -- not just the Postgres chunk rows.
    hits = VectorStore(source_id=f"video_{video.id}").query(query_text="hello world", n_results=5)
    assert hits == []
