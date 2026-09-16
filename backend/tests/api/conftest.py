import shutil

import pytest


@pytest.fixture(autouse=True)
def _chroma_client_isolation(tmp_path, monkeypatch):
    """Resets the Chroma client singleton and its persist directory before and
    after every test under tests/api, mirroring tests/app/conftest.py's
    isolation fixture. Without this, every API-level test that uploads a
    document or submits a video leaves a real Chroma collection behind
    permanently in ./data/chroma."""
    import app.vectorstore.store as store_module
    import app.vectorstore.embedding as embedding_module
    from app.llm.registry import reset_registry

    persist_dir = tmp_path / "chroma"
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(persist_dir))
    from core.config import get_settings
    get_settings.cache_clear()

    store_module._client = None
    embedding_module.reset_ollama_client()
    reset_registry()
    shutil.rmtree(persist_dir, ignore_errors=True)

    yield

    store_module._client = None
    embedding_module.reset_ollama_client()
    reset_registry()
    shutil.rmtree(persist_dir, ignore_errors=True)
