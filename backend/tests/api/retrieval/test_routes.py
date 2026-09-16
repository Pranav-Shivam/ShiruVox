import uuid

from fastapi.testclient import TestClient

from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.vectorstore.store import VectorStore
from core.db import get_db_client
from main import app
from migrations.apply import apply_all

client = TestClient(app)


def test_search_returns_matching_chunk():
    apply_all()
    db = get_db_client()
    source_id = uuid.uuid4().hex[:32]
    chunk = ChunkSchema(
        id=uuid.uuid4().hex[:32],
        source_type="document",
        source_id=source_id,
        position=0,
        text="Mount Everest is the tallest mountain above sea level on Earth.",
        page_number=1,
    )
    ChunkRepository().insert_many(db, [chunk])
    VectorStore(source_id=f"document_{source_id}").add(
        ids=[chunk.id], documents=[chunk.text], metadatas=[{"page_number": 1}]
    )

    response = client.post(
        "/api/v1/retrieval/search",
        json={"source_type": "document", "source_id": source_id, "query": "tallest mountain", "n_results": 3},
    )

    assert response.status_code == 200
    hits = response.json()["data"]["hits"]
    assert any(h["chunk_id"] == chunk.id for h in hits)
