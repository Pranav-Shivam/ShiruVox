import shutil
import uuid

from app.ingestion.simple_text import SimpleTextSource
from app.vectorstore.store import VectorStore


def test_ingested_chunks_are_queryable(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(tmp_path / "chroma"))
    from core.config import get_settings
    get_settings.cache_clear()
    import app.vectorstore.store as store_module
    store_module._client = None

    source = SimpleTextSource()
    chunks = source.extract(
        "Mount Everest is the tallest mountain above sea level.\n\n"
        "The Pacific Ocean is the largest and deepest ocean on Earth."
    )

    source_id = uuid.uuid4().hex
    store = VectorStore(source_id)
    store.add(
        ids=[f"chunk-{i}" for i in range(len(chunks))],
        documents=[c.text for c in chunks],
        metadatas=[c.metadata for c in chunks],
    )

    results = store.query("What is the tallest mountain?", n_results=1)

    assert "Everest" in results[0]["document"]

    shutil.rmtree(tmp_path / "chroma", ignore_errors=True)
