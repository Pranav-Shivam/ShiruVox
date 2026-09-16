import uuid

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
