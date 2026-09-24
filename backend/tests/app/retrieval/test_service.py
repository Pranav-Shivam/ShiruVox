import uuid

import pytest

from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.retrieval.service import RetrievalService, _rrf_merge
from app.vectorstore.store import VectorStore
from core.db import get_db_client
from migrations.apply import apply_all


def test_rrf_merge_prefers_ids_ranked_high_in_both_lists():
    vector_ranked = ["a", "b", "c"]
    keyword_ranked = ["b", "a", "c"]

    merged = _rrf_merge(vector_ranked, keyword_ranked)

    assert merged[0] in ("a", "b")
    assert set(merged) == {"a", "b", "c"}


def test_rrf_merge_handles_empty_list():
    assert _rrf_merge(["a", "b"], []) == ["a", "b"]
    assert _rrf_merge([], []) == []


def test_hybrid_search_respects_page_window():
    apply_all()
    client = get_db_client()
    source_id = uuid.uuid4().hex[:32]
    in_range = ChunkSchema(
        id=uuid.uuid4().hex[:32],
        source_type="document",
        source_id=source_id,
        position=0,
        text="energy energy energy metabolism",
        page_number=1,
    )
    out_of_range = ChunkSchema(
        id=uuid.uuid4().hex[:32],
        source_type="document",
        source_id=source_id,
        position=1,
        text="energy energy energy metabolism",
        page_number=10,
    )
    ChunkRepository().insert_many(client, [in_range, out_of_range])
    VectorStore(source_id=f"document_{source_id}").add(
        ids=[in_range.id, out_of_range.id],
        documents=[in_range.text, out_of_range.text],
        metadatas=[{"page_number": 1}, {"page_number": 10}],
    )

    hits = RetrievalService().hybrid_search(
        client,
        source_type="document",
        source_id=source_id,
        query="energy metabolism",
        n_results=5,
        page_number=1,
        page_window=2,
    )

    hit_ids = [h.chunk_id for h in hits]
    assert in_range.id in hit_ids
    assert out_of_range.id not in hit_ids


class _FakeProvider:
    def __init__(self):
        self.calls = 0

    def complete(self, messages):
        self.calls += 1
        return type("R", (), {"text": "hypothetical"})()


class _FakeVectorStore:
    instances: list = []

    def __init__(self, source_id):
        self.queries = []
        _FakeVectorStore.instances.append(self)

    def query(self, query_text, n_results):
        self.queries.append((query_text, n_results))
        return [{"id": "v1"}, {"id": "v2"}, {"id": "shared"}]


class _FakeRepo:
    def __init__(self):
        self.keyword_calls = 0

    def keyword_search(self, client, source_type, source_id, query, limit, page_number=None, page_window=None):
        self.keyword_calls += 1
        return ["k1", "shared"]

    def get_by_ids(self, client, ids):
        return [
            type("C", (), {"id": i, "text": i, "page_number": None, "timestamp_seconds": None})()
            for i in ids
        ]


def _patched_service(monkeypatch):
    import app.retrieval.service as svc

    provider = _FakeProvider()
    _FakeVectorStore.instances = []
    monkeypatch.setattr(svc, "get_provider", lambda name, api_key=None: provider)
    monkeypatch.setattr(svc, "VectorStore", _FakeVectorStore)
    service = RetrievalService()
    service._repo = _FakeRepo()
    return service, provider


def _search(service, **kw):
    return service.hybrid_search(
        None, source_type="document", source_id="s", query="q",
        n_results=3, provider_name="ollama", **kw,
    )


def test_defaults_use_hyde_hybrid_and_default_overfetch(monkeypatch):
    service, provider = _patched_service(monkeypatch)

    hits = _search(service)

    assert provider.calls == 1
    assert _FakeVectorStore.instances[0].queries == [("hypothetical", 12)]
    assert service._repo.keyword_calls == 1
    assert hits[0].chunk_id == "shared"


def test_use_hyde_false_skips_llm_and_queries_raw_query(monkeypatch):
    service, provider = _patched_service(monkeypatch)

    _search(service, use_hyde=False)

    assert provider.calls == 0
    assert _FakeVectorStore.instances[0].queries[0][0] == "q"


def test_overfetch_overrides_vector_fetch_size(monkeypatch):
    service, _ = _patched_service(monkeypatch)

    _search(service, overfetch=25)

    assert _FakeVectorStore.instances[0].queries[0][1] == 25


def test_mode_vector_skips_keyword_search(monkeypatch):
    service, _ = _patched_service(monkeypatch)

    hits = _search(service, mode="vector")

    assert service._repo.keyword_calls == 0
    assert [h.chunk_id for h in hits] == ["v1", "v2", "shared"]


def test_mode_keyword_skips_vector_and_hyde(monkeypatch):
    service, provider = _patched_service(monkeypatch)

    hits = _search(service, mode="keyword")

    assert provider.calls == 0
    assert _FakeVectorStore.instances == []
    assert [h.chunk_id for h in hits] == ["k1", "shared"]


def test_invalid_mode_raises(monkeypatch):
    service, _ = _patched_service(monkeypatch)

    with pytest.raises(ValueError):
        _search(service, mode="bogus")


def test_rrf_merge_k_defaults_to_module_constant():
    lists = (["a", "b"], ["b", "c"])
    assert _rrf_merge(*lists) == _rrf_merge(*lists, k=60)
    assert set(_rrf_merge(*lists, k=1)) == {"a", "b", "c"}


def test_rrf_k_passed_through_hybrid_search(monkeypatch):
    import app.retrieval.service as svc

    seen = {}
    real = svc._rrf_merge

    def spy(*lists, k=svc.RRF_K):
        seen["k"] = k
        return real(*lists, k=k)

    monkeypatch.setattr(svc, "_rrf_merge", spy)
    service, _ = _patched_service(monkeypatch)

    _search(service, rrf_k=7)

    assert seen["k"] == 7
