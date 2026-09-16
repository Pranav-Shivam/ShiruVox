import shutil
import uuid

from app.vectorstore.store import VectorStore


def test_add_and_query_returns_matching_document(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(tmp_path / "chroma"))
    from core.config import get_settings
    get_settings.cache_clear()
    import app.vectorstore.store as store_module
    store_module._client = None

    source_id = uuid.uuid4().hex
    store = VectorStore(source_id)
    store.add(
        ids=["chunk-1", "chunk-2"],
        documents=["The sky is blue because of Rayleigh scattering.", "Grass is green because of chlorophyll."],
        metadatas=[{"page": 1}, {"page": 2}],
    )

    results = store.query("Why is the sky blue?", n_results=1)

    assert len(results) == 1
    assert results[0]["id"] == "chunk-1"
    assert "Rayleigh" in results[0]["document"]

    shutil.rmtree(tmp_path / "chroma", ignore_errors=True)
