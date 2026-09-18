# backend/tests/app/study/test_service.py
import uuid
from unittest.mock import MagicMock, patch

from app.documents.repository import DocumentRepository
from app.documents.schema import DocumentSchema
from app.llm.base import CompletionResult
from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.study.repository import PageSummaryRepository
from app.study.service import StudyService, _parse_completion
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


def test_get_or_generate_creates_and_caches_summary():
    apply_all()
    client = get_db_client()
    doc = _make_doc_with_chunk(client, "The mitochondria is the powerhouse of the cell.")

    first = StudyService().get_or_generate(client, doc.id, 1)
    assert first.explanation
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
    mock_provider.complete.return_value = CompletionResult(
        text="EXPLANATION:\nCells make energy.\nKEY_TERMS:\nmitochondria, ATP",
        provider="ollama", model="test-model",
    )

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
        mock_provider.complete.return_value = CompletionResult(
            text="EXPLANATION:\nx\nKEY_TERMS:\ny", provider="ollama", model="test-model",
        )
        return mock_provider

    with patch.object(study_service_module, "get_provider", fake_get_provider):
        StudyService().get_or_generate(client, doc.id, 1, api_key="sk-test-123")

    assert captured["api_key"] == "sk-test-123"


def test_parse_completion_handles_case_insensitive_key_terms_marker():
    """Regression: a differently-cased KEY_TERMS marker used to leak the raw
    unsplit tail into `explanation` and left `key_terms` empty, permanently
    poisoning the cached row (UNIQUE constraint prevents regeneration)."""
    text = "EXPLANATION:\nCells make energy.\nkey_terms:\nmitochondria, ATP"

    explanation, key_terms = _parse_completion(text)

    assert explanation == "Cells make energy."
    assert "key_terms" not in explanation.lower()
    assert "mitochondria, ATP" not in explanation
    assert key_terms == "mitochondria, ATP"


def test_get_or_generate_persists_correctly_with_lowercase_marker():
    apply_all()
    client = get_db_client()
    doc = _make_doc_with_chunk(client, "The mitochondria is the powerhouse of the cell.")

    mock_provider = MagicMock()
    mock_provider.complete.return_value = CompletionResult(
        text="EXPLANATION:\nCells make energy.\nkey_terms:\nmitochondria, ATP",
        provider="ollama", model="test-model",
    )

    with patch("app.study.service.get_provider", return_value=mock_provider):
        result = StudyService().get_or_generate(client, doc.id, 1)

    assert result.explanation == "Cells make energy."
    assert "key_terms" not in result.explanation.lower()
    assert result.key_terms == "mitochondria, ATP"
