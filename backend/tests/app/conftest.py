import shutil

import pytest


@pytest.fixture(autouse=True)
def _chroma_client_isolation(tmp_path, monkeypatch):
    """Resets the Chroma client singleton and its persist directory before and
    after every test under tests/app, so vectorstore/ingestion tests never
    depend on execution order."""
    import app.vectorstore.store as store_module

    persist_dir = tmp_path / "chroma"
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(persist_dir))
    from core.config import get_settings
    get_settings.cache_clear()

    store_module._client = None
    shutil.rmtree(persist_dir, ignore_errors=True)

    yield

    store_module._client = None
    shutil.rmtree(persist_dir, ignore_errors=True)
