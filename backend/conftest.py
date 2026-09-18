import os
from pathlib import Path

import pytest

if not (Path(__file__).parent / ".env").exists():
    os.environ.setdefault("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/shiruvox")
    os.environ.setdefault("JWT_SECRET", "dev-secret-change-me")


@pytest.fixture(autouse=True)
def _reset_settings_cache():
    yield
    from core.config import get_settings
    get_settings.cache_clear()


@pytest.fixture(scope="session", autouse=True)
def _cleanup_users_table():
    yield
    from core.db import get_db_client
    client = get_db_client()

    # Truncate every table Phase 2a introduced, in addition to users, so
    # tests don't leave orphaned rows behind across runs. CASCADE handles
    # the FK order (document_tags/page_summaries -> documents/tags) without
    # having to hand-sequence individual statements.
    tables = [
        "public.shiruvox_chunks",
        "public.shiruvox_page_summaries",
        "public.shiruvox_document_tags",
        "public.shiruvox_documents",
        "public.shiruvox_tags",
        "public.shiruvox_videos",
        "public.shiruvox_audio",
        "public.shiruvox_conversations",
        "public.shiruvox_messages",
        "public.shiruvox_notes",
        "public.shiruvox_voice_turns",
        "public.shiruvox_voice_facts",
        "public.shiruvox_users",
    ]
    existing = []
    for table in tables:
        cols, rows = client.fetch("SELECT to_regclass(%s)", (table,))
        if rows and rows[0][0] is not None:
            existing.append(table)
    if existing:
        client.execute(f"TRUNCATE TABLE {', '.join(existing)} CASCADE")
