# backend/tests/app/study/test_service.py
import uuid
from unittest.mock import MagicMock, patch

from app.documents.repository import DocumentRepository
from app.documents.schema import DocumentSchema
from app.llm.base import CompletionResult
from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.study.repository import PageSummaryRepository
from app.study.service import StudyService
from core.db import get_db_client
from migrations.apply import apply_all


def _make_doc_with_chunk(client, text: str):
    doc = DocumentRepository().insert(
        client, DocumentSchema(id=uuid.uuid4().hex[:32], user_id=uuid.uuid4().hex[:32], title="Bio", filename="bio.pdf")
    )
    ChunkRepository().insert_many(client, [
        ChunkSchema(id=uuid.uuid4().hex[:32], source_type="document", source_id=doc.id,
                    position=0, page_number=1, text=text)
    ])
    return doc


def _json_completion(explained_simple: str, key_terms: str) -> CompletionResult:
    return CompletionResult(
        text=f'{{"explained_simple": "{explained_simple}", "key_terms": "{key_terms}"}}',
        provider="ollama", model="test-model",
    )


def test_get_or_generate_creates_and_caches_summary():
    apply_all()
    client = get_db_client()
    doc = _make_doc_with_chunk(client, "The mitochondria is the powerhouse of the cell.")

    first = StudyService().get_or_generate(client, doc.id, 1)
    assert first.extracted_info == "The mitochondria is the powerhouse of the cell."
    assert first.explained_simple
    assert first.key_terms

    cached = PageSummaryRepository().get(client, doc.id, 1)
    assert cached.id == first.id  # second call hits the cache, doesn't regenerate

    second = StudyService().get_or_generate(client, doc.id, 1)
    assert second.id == first.id


def test_get_or_generate_does_not_call_llm_again_on_cache_hit():
    """Proves the cache check actually short-circuits before any LLM call —
    not just that the result happens to match (which would incidentally pass
    even if the second call re-generated, due to the UNIQUE constraint)."""
    apply_all()
    client = get_db_client()
    doc = _make_doc_with_chunk(client, "The mitochondria is the powerhouse of the cell.")

    mock_provider = MagicMock()
    mock_provider.complete.return_value = _json_completion("Cells make energy.", "mitochondria, ATP")

    with patch("app.study.service.get_provider", return_value=mock_provider) as mock_get_provider:
        first = StudyService().get_or_generate(client, doc.id, 1)
        second = StudyService().get_or_generate(client, doc.id, 1)

    assert first.id == second.id
    assert mock_provider.complete.call_count == 1  # not called again on the cached second invocation
    assert mock_get_provider.call_count == 1


def test_get_or_generate_threads_api_key_to_provider():
    import app.study.service as study_service_module

    apply_all()
    client = get_db_client()
    doc = _make_doc_with_chunk(client, "The mitochondria is the powerhouse of the cell.")

    captured = {}

    def fake_get_provider(name, api_key=None):
        captured["api_key"] = api_key
        mock_provider = MagicMock()
        mock_provider.complete.return_value = _json_completion("x", "y")
        return mock_provider

    with patch.object(study_service_module, "get_provider", fake_get_provider):
        StudyService().get_or_generate(client, doc.id, 1, api_key="sk-test-123")

    assert captured["api_key"] == "sk-test-123"


def test_get_or_generate_returns_none_for_page_with_no_chunk():
    apply_all()
    client = get_db_client()
    doc = _make_doc_with_chunk(client, "Only page 1 has a chunk.")

    assert StudyService().get_or_generate(client, doc.id, 2) is None


def test_get_or_generate_tolerates_malformed_json_from_provider():
    """A provider that ignores the JSON-only instruction and wraps its answer
    in prose/markdown fences must not crash the page -- parse_json_loosely
    handles extraction, and a still-unparseable reply degrades to empty
    explained_simple/key_terms rather than raising."""
    apply_all()
    client = get_db_client()
    doc = _make_doc_with_chunk(client, "The mitochondria is the powerhouse of the cell.")

    mock_provider = MagicMock()
    mock_provider.complete.return_value = CompletionResult(
        text="Sorry, I can't help with that.", provider="ollama", model="test-model",
    )

    with patch("app.study.service.get_provider", return_value=mock_provider):
        result = StudyService().get_or_generate(client, doc.id, 1)

    assert result.extracted_info == "The mitochondria is the powerhouse of the cell."
    assert result.explained_simple == ""
    assert result.key_terms == ""


def test_generate_for_pages_stores_a_summary_per_page():
    apply_all()
    client = get_db_client()
    doc = DocumentRepository().insert(
        client, DocumentSchema(id=uuid.uuid4().hex[:32], user_id=uuid.uuid4().hex[:32], title="Bio", filename="bio.pdf")
    )

    mock_provider = MagicMock()
    mock_provider.complete.return_value = _json_completion("Cells make energy.", "mitochondria, ATP")

    with patch("app.study.service.get_provider", return_value=mock_provider):
        StudyService().generate_for_pages(client, doc.id, [(1, "Page one text."), (2, "Page two text.")])

    first = PageSummaryRepository().get(client, doc.id, 1)
    second = PageSummaryRepository().get(client, doc.id, 2)
    assert first.extracted_info == "Page one text."
    assert second.extracted_info == "Page two text."
    assert first.explained_simple == "Cells make energy."


def test_generate_for_pages_skips_a_failing_page_without_raising():
    apply_all()
    client = get_db_client()
    doc = DocumentRepository().insert(
        client, DocumentSchema(id=uuid.uuid4().hex[:32], user_id=uuid.uuid4().hex[:32], title="Bio", filename="bio.pdf")
    )

    mock_provider = MagicMock()
    mock_provider.complete.side_effect = [RuntimeError("provider down"), _json_completion("ok", "term")]

    with patch("app.study.service.get_provider", return_value=mock_provider):
        StudyService().generate_for_pages(client, doc.id, [(1, "Page one text."), (2, "Page two text.")])

    assert PageSummaryRepository().get(client, doc.id, 1) is None
    assert PageSummaryRepository().get(client, doc.id, 2) is not None


def test_generate_for_pages_noop_on_empty_list():
    apply_all()
    client = get_db_client()
    # Must not raise (ThreadPoolExecutor(max_workers=0) would) and must not call the provider.
    with patch("app.study.service.get_provider") as mock_get_provider:
        StudyService().generate_for_pages(client, uuid.uuid4().hex[:32], [])
    mock_get_provider.assert_not_called()
