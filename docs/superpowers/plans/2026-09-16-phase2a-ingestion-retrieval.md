# Phase 2a — Ingestion & Retrieval Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the document/video ingestion and hybrid-retrieval half of Phase 2 — PDF upload with page-level chunking, YouTube transcript ingestion, a shared chunk store with hybrid (vector + keyword) search via Reciprocal Rank Fusion and HyDE, and per-page AI study summaries. This is the ingestion-side dispatch group from the Phase 2 design spec; the conversation-side group (chat/notes/search) is Plan 2b, built after this lands.

**Architecture:** Four new backend modules (`app/retrieval`, `app/documents`, `app/youtube`, `app/study`) on top of Phase 1's `app/llm`, `app/vectorstore`, `app/auth`. `app/retrieval` is the single owner of the shared `chunks` table (Postgres, with a `tsvector` column for keyword search) and of Chroma vector search; `app/documents` and `app/youtube` do source-specific extraction/chunking and call into `app/retrieval`'s repository to persist. Phase 1's final review parked 4 LLM-subsystem findings (no error taxonomy, colliding failure modes, no None-guard, per-call client construction) because nothing consumed `app/llm` yet — this plan's first task closes them before building on top.

**Tech Stack:** FastAPI, Postgres 18 (`tsvector`/`ts_rank`/`plainto_tsquery` for keyword search), ChromaDB (existing Phase 1 `VectorStore`), PyMuPDF (`pymupdf`, real API verified via Context7 — page-level PDF text extraction), `youtube-transcript-api` v1.x (real API verified via Context7 — `YouTubeTranscriptApi().fetch(video_id)`).

**Spec:** `docs/superpowers/specs/2026-09-16-phase2-document-youtube-rag-design.md`

## Global Constraints

- 2-part Postgres naming: every table is `public.<table>`, never 3-part.
- Route handlers use plain `def`, never `async def` (matches Phase 0/1).
- Every route returns the `ApiResponse[T]` envelope via `ok()`/`created()` from `core.utils.api_status_mapping`; every route decorator has `summary=`/`description=`.
- Every table: soft-delete (`deleted_at TIMESTAMPTZ`) + audit columns (`created_by`, `updated_by`, `created_at`, `updated_at`) per module-architecture.md, except pure join/cache tables (`document_tags`, `page_summaries`) which don't need independent lifecycle.
- Repository writes use `execute()`, not `fetch()+RETURNING` (invariant 6 — rollback on write failure). Reads use `fetch()`.
- ID generation: `core.utils.id.generate_id()` (relocated from `app/auth/helper.py` in Task 1) — every new row's `id` column uses this, matching the existing 32-char hex id shape.
- Real local Postgres 18 (database `shiruvox`, user/pass `postgres`/`postgres`), real Chroma, real local Ollama for every test — no mocking, matching Phase 0/1's established pattern.
- LLM calls outside `app/llm` must catch `app.llm.base.LLMError`, never a raw provider SDK exception (Task 1 introduces this).
- Fixed embedding model policy (chat_with_youtube's requirement) is automatically satisfied: `VectorStore`/`OllamaEmbeddingFunction` always uses `nomic-embed-text`, never varies per source — this plan does not touch that.
- Use this exact Python interpreter for every command: `C:\Users\prana\AppData\Local\Programs\Python\Python311\python.exe`. Run pytest from `E:\Work\Product\ShiruVox\backend`.
- Migrations are plain SQL files in `backend/migrations/`, applied via `python -m migrations.apply` (tracked in `public._migrations`, idempotent via `CREATE TABLE IF NOT EXISTS`).

---

### Task 1: LLM subsystem hardening + shared ID utility

Closes Phase 1's parked I6-I9 findings (no error taxonomy, registry failure-mode collision, no None-guard, per-call client construction) before anything in this plan builds on `app/llm`. Also relocates `generate_id()` to a shared location every new module in this plan needs.

**Files:**
- Create: `backend/core/utils/id.py`
- Modify: `backend/app/auth/helper.py` (import `generate_id` from new location instead of defining it)
- Modify: `backend/app/llm/base.py` (add `LLMError`, add a text-guard helper)
- Modify: `backend/app/llm/openai_provider.py`, `anthropic_provider.py`, `gemini_provider.py`, `ollama_provider.py` (wrap SDK errors, apply text-guard)
- Modify: `backend/app/llm/registry.py` (explicit missing-key guards, instance caching)
- Modify: `backend/app/vectorstore/embedding.py` (cache the Ollama client at module level)
- Test: `backend/tests/core/test_id.py`, `backend/tests/app/llm/test_llm_error_handling.py`

**Interfaces:**
- Consumes: nothing new.
- Produces: `core.utils.id.generate_id() -> str`; `app.llm.base.LLMError(Exception)`; `get_provider(name: str) -> LLMProvider` now raises `LLMError` for a known-but-unconfigured provider and `ValueError` only for a genuinely unknown name; `get_provider` returns the same cached instance for repeated calls with the same name.

- [ ] **Step 1: Write the failing test for the relocated ID utility**

```python
# backend/tests/core/test_id.py
from core.utils.id import generate_id


def test_generate_id_returns_32_char_hex():
    value = generate_id()
    assert len(value) == 32
    int(value, 16)  # raises ValueError if not hex


def test_generate_id_is_unique():
    assert generate_id() != generate_id()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/core/test_id.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'core.utils.id'`

- [ ] **Step 3: Create the shared ID utility and update auth to use it**

```python
# backend/core/utils/id.py
import hashlib
import uuid


def generate_id() -> str:
    return hashlib.sha256(uuid.uuid4().bytes).hexdigest()[:32]
```

Modify `backend/app/auth/helper.py` — replace the local `generate_id` definition:
```python
import bcrypt

from app.auth.constant import ALLOWED_SORT_COLUMNS, DEFAULT_SORT_COLUMN
from core.utils.id import generate_id

__all__ = ["generate_id", "safe_sort_column", "hash_password", "verify_password"]


def safe_sort_column(sort_by: str) -> str:
    col = sort_by.upper()
    return col if col in ALLOWED_SORT_COLUMNS else DEFAULT_SORT_COLUMN


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
```
(Removed the `hashlib`/`uuid` imports from `helper.py` — no longer needed there.)

- [ ] **Step 4: Run test to verify it passes, and confirm auth tests still pass**

Run: `pytest tests/core/test_id.py tests/app/auth -v`
Expected: all pass — `app/auth/helper.py` still exposes `generate_id` (now re-exported), so nothing importing `from app.auth.helper import generate_id` breaks.

- [ ] **Step 5: Write the failing tests for LLM error handling**

```python
# backend/tests/app/llm/test_llm_error_handling.py
import pytest

from app.llm.base import ChatMessage, LLMError
from app.llm.ollama_provider import OllamaProvider
from app.llm.registry import get_provider
from core.config import get_settings


def test_registry_raises_llm_error_when_openai_key_missing(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    get_settings.cache_clear()
    with pytest.raises(LLMError):
        get_provider("openai")
    get_settings.cache_clear()


def test_registry_raises_llm_error_when_gemini_key_missing(monkeypatch):
    # Regression for I7: gemini's own construction used to raise a bare
    # ValueError, colliding with the registry's "unknown provider" ValueError.
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    get_settings.cache_clear()
    with pytest.raises(LLMError):
        get_provider("gemini")
    get_settings.cache_clear()


def test_registry_raises_value_error_for_unknown_provider_name():
    with pytest.raises(ValueError):
        get_provider("not-a-real-provider")


def test_registry_caches_provider_instances():
    first = get_provider("ollama")
    second = get_provider("ollama")
    assert first is second


def test_ollama_provider_wraps_sdk_error_as_llm_error():
    provider = OllamaProvider(host=get_settings().ollama_host)
    with pytest.raises(LLMError):
        provider.complete([ChatMessage(role="user", content="hi")], model="definitely-not-a-real-model-xyz")


def test_ensure_text_rejects_none_and_empty():
    from app.llm.base import _ensure_text
    with pytest.raises(LLMError):
        _ensure_text(None)
    with pytest.raises(LLMError):
        _ensure_text("")
    assert _ensure_text("hello") == "hello"
```

- [ ] **Step 6: Run test to verify it fails**

Run: `pytest tests/app/llm/test_llm_error_handling.py -v`
Expected: FAIL — `ImportError: cannot import name 'LLMError' from 'app.llm.base'`

- [ ] **Step 7: Add `LLMError` and the text-guard helper to `app/llm/base.py`**

```python
# backend/app/llm/base.py
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


class LLMError(Exception):
    """Raised for any LLM provider failure — missing config, SDK error, or empty completion."""


@dataclass
class ChatMessage:
    role: str
    content: str


@dataclass
class CompletionResult:
    text: str
    provider: str
    model: str


def _ensure_text(text: Optional[str]) -> str:
    if not text:
        raise LLMError("LLM provider returned an empty completion.")
    return text


class LLMProvider(ABC):
    name: str
    default_model: str

    @abstractmethod
    def complete(self, messages: list[ChatMessage], model: Optional[str] = None) -> CompletionResult:
        """Send messages to the provider and return a single completion."""
```

- [ ] **Step 8: Wrap each provider's SDK calls and apply the text-guard**

```python
# backend/app/llm/openai_provider.py
from typing import Optional

import openai
from openai import OpenAI

from app.llm.base import ChatMessage, CompletionResult, LLMError, LLMProvider, _ensure_text


class OpenAIProvider(LLMProvider):
    name = "openai"
    default_model = "gpt-4o-mini"

    def __init__(self, api_key: str) -> None:
        self._client = OpenAI(api_key=api_key)

    def complete(self, messages: list[ChatMessage], model: Optional[str] = None) -> CompletionResult:
        chosen_model = model or self.default_model
        try:
            response = self._client.chat.completions.create(
                model=chosen_model,
                messages=[{"role": m.role, "content": m.content} for m in messages],
            )
        except openai.OpenAIError as exc:
            raise LLMError(f"OpenAI request failed: {exc}") from exc
        text = _ensure_text(response.choices[0].message.content)
        return CompletionResult(text=text, provider=self.name, model=chosen_model)
```

```python
# backend/app/llm/anthropic_provider.py
from typing import Optional

import anthropic
from anthropic import Anthropic

from app.llm.base import ChatMessage, CompletionResult, LLMError, LLMProvider, _ensure_text


class AnthropicProvider(LLMProvider):
    name = "anthropic"
    default_model = "claude-haiku-4-5"

    def __init__(self, api_key: str) -> None:
        self._client = Anthropic(api_key=api_key)

    def complete(self, messages: list[ChatMessage], model: Optional[str] = None) -> CompletionResult:
        chosen_model = model or self.default_model
        system_parts = [m.content for m in messages if m.role == "system"]
        turns = [{"role": m.role, "content": m.content} for m in messages if m.role != "system"]
        kwargs = {"model": chosen_model, "max_tokens": 1024, "messages": turns}
        if system_parts:
            kwargs["system"] = "\n".join(system_parts)
        try:
            response = self._client.messages.create(**kwargs)
        except anthropic.AnthropicError as exc:
            raise LLMError(f"Anthropic request failed: {exc}") from exc
        if not response.content:
            raise LLMError("Anthropic returned an empty completion.")
        text = _ensure_text(response.content[0].text)
        return CompletionResult(text=text, provider=self.name, model=chosen_model)
```

```python
# backend/app/llm/gemini_provider.py
from typing import Optional

from google import genai
from google.genai import errors as genai_errors

from app.llm.base import ChatMessage, CompletionResult, LLMError, LLMProvider, _ensure_text


class GeminiProvider(LLMProvider):
    name = "gemini"
    default_model = "gemini-2.5-flash"

    def __init__(self, api_key: str) -> None:
        self._client = genai.Client(api_key=api_key)

    def complete(self, messages: list[ChatMessage], model: Optional[str] = None) -> CompletionResult:
        chosen_model = model or self.default_model
        prompt = "\n\n".join(f"{m.role}: {m.content}" for m in messages)
        try:
            response = self._client.models.generate_content(model=chosen_model, contents=prompt)
        except genai_errors.APIError as exc:
            raise LLMError(f"Gemini request failed: {exc}") from exc
        text = _ensure_text(response.text)
        return CompletionResult(text=text, provider=self.name, model=chosen_model)
```

```python
# backend/app/llm/ollama_provider.py
from typing import Optional

import ollama
from ollama import Client

from app.llm.base import ChatMessage, CompletionResult, LLMError, LLMProvider, _ensure_text


class OllamaProvider(LLMProvider):
    name = "ollama"
    default_model = "qwen3.5:4b"

    def __init__(self, host: str = "http://localhost:11434") -> None:
        self._client = Client(host=host)

    def complete(self, messages: list[ChatMessage], model: Optional[str] = None) -> CompletionResult:
        chosen_model = model or self.default_model
        try:
            response = self._client.chat(
                model=chosen_model,
                messages=[{"role": m.role, "content": m.content} for m in messages],
            )
        except ollama.ResponseError as exc:
            raise LLMError(f"Ollama request failed: {exc}") from exc
        text = _ensure_text(response.message.content)
        return CompletionResult(text=text, provider=self.name, model=chosen_model)
```

- [ ] **Step 9: Add missing-key guards and instance caching to the registry**

```python
# backend/app/llm/registry.py
from app.llm.anthropic_provider import AnthropicProvider
from app.llm.base import LLMError, LLMProvider
from app.llm.gemini_provider import GeminiProvider
from app.llm.ollama_provider import OllamaProvider
from app.llm.openai_provider import OpenAIProvider
from core.config import get_settings

_instances: dict[str, LLMProvider] = {}


def get_provider(name: str) -> LLMProvider:
    if name in _instances:
        return _instances[name]

    settings = get_settings()
    if name == "openai":
        if not settings.openai_api_key:
            raise LLMError("OpenAI is not configured (OPENAI_API_KEY is missing).")
        provider = OpenAIProvider(api_key=settings.openai_api_key)
    elif name == "anthropic":
        if not settings.anthropic_api_key:
            raise LLMError("Anthropic is not configured (ANTHROPIC_API_KEY is missing).")
        provider = AnthropicProvider(api_key=settings.anthropic_api_key)
    elif name == "gemini":
        if not settings.gemini_api_key:
            raise LLMError("Gemini is not configured (GEMINI_API_KEY is missing).")
        provider = GeminiProvider(api_key=settings.gemini_api_key)
    elif name == "ollama":
        provider = OllamaProvider(host=settings.ollama_host)
    else:
        raise ValueError(f"Unknown LLM provider: {name}")

    _instances[name] = provider
    return provider
```

- [ ] **Step 10: Cache the Ollama embedding client at module level**

```python
# backend/app/vectorstore/embedding.py
from typing import Optional

from chromadb import Documents, EmbeddingFunction, Embeddings
from ollama import Client

from core.config import get_settings

_ollama_client: Optional[Client] = None


def _get_ollama_client() -> Client:
    global _ollama_client
    if _ollama_client is None:
        _ollama_client = Client(host=get_settings().ollama_host)
    return _ollama_client


def reset_ollama_client() -> None:
    global _ollama_client
    _ollama_client = None


class OllamaEmbeddingFunction(EmbeddingFunction):
    def __init__(self, model: str = "nomic-embed-text") -> None:
        self._client = _get_ollama_client()
        self._model = model

    def __call__(self, input: Documents) -> Embeddings:
        response = self._client.embed(model=self._model, input=list(input))
        return response.embeddings
```

- [ ] **Step 11: Run test to verify it passes**

Run: `pytest tests/app/llm/test_llm_error_handling.py -v`
Expected: 6 passed. `test_registry_caches_provider_instances` requires real local Ollama running (no key needed for Ollama).

- [ ] **Step 12: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: all previously-passing tests still pass (existing provider tests still work — they call the same public interface, only the internals changed).

- [ ] **Step 13: Commit**

```bash
git add backend/core/utils/id.py backend/app/auth/helper.py backend/app/llm backend/app/vectorstore/embedding.py backend/tests/core/test_id.py backend/tests/app/llm/test_llm_error_handling.py
git commit -m "feat(backend): add LLMError taxonomy, registry key guards+caching, shared ID utility"
```

---

### Task 2: `chunks` table + `app/retrieval` storage layer

**Files:**
- Create: `backend/migrations/0003_create_chunks.sql`
- Create: `backend/app/retrieval/__init__.py` (empty), `constant.py`, `enum.py`, `schema.py`, `repository.py`
- Test: `backend/tests/app/retrieval/__init__.py` (empty), `test_repository.py`

**Interfaces:**
- Consumes: `core.utils.id.generate_id` (Task 1), `core.db.get_db_client`/`DBClient` (Phase 0).
- Produces: `ChunkSchema` dataclass; `ChunkRepository.insert_many(client, chunks: list[ChunkSchema]) -> None`, `.get_by_ids(client, ids: list[str]) -> list[ChunkSchema]`, `.keyword_search(client, source_type, source_id, query, limit=10, page_number=None, page_window=None) -> list[str]` (returns chunk ids ranked by `ts_rank`). Task 3's retrieval service and Tasks 6/9's ingestion services consume these exact names.

- [ ] **Step 1: Write the migration**

```sql
-- backend/migrations/0003_create_chunks.sql
CREATE TABLE IF NOT EXISTS public.chunks (
    id VARCHAR(32) PRIMARY KEY,
    source_type VARCHAR(16) NOT NULL,
    source_id VARCHAR(32) NOT NULL,
    position INTEGER NOT NULL,
    page_number INTEGER,
    timestamp_seconds NUMERIC,
    text TEXT NOT NULL,
    search_vector TSVECTOR NOT NULL,
    created_by VARCHAR(64),
    updated_by VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS chunks_search_vector_idx ON public.chunks USING GIN (search_vector);
CREATE INDEX IF NOT EXISTS chunks_source_idx ON public.chunks (source_type, source_id);
```

Run: `python -m migrations.apply` from `backend/`, then confirm: `psql -U postgres -d shiruvox -c "\d public.chunks"` shows the table (or run the equivalent check via `python -c "from core.db import get_db_client; print(get_db_client().fetch('SELECT to_regclass(%s)', ['public.chunks']))"`).

- [ ] **Step 2: Write the failing test**

```python
# backend/tests/app/retrieval/test_repository.py
import uuid

from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from core.db import get_db_client
from migrations.apply import apply_all


def _chunk(source_id: str, position: int, text: str, page_number=None) -> ChunkSchema:
    return ChunkSchema(
        id=uuid.uuid4().hex[:32],
        source_type="document",
        source_id=source_id,
        position=position,
        text=text,
        page_number=page_number,
    )


def test_insert_many_and_get_by_ids():
    apply_all()
    client = get_db_client()
    source_id = uuid.uuid4().hex[:32]
    chunks = [_chunk(source_id, 0, "the mitochondria is the powerhouse of the cell", page_number=1)]

    ChunkRepository().insert_many(client, chunks)
    fetched = ChunkRepository().get_by_ids(client, [chunks[0].id])

    assert len(fetched) == 1
    assert fetched[0].text == chunks[0].text
    assert fetched[0].page_number == 1


def test_keyword_search_ranks_matching_chunk_first():
    apply_all()
    client = get_db_client()
    source_id = uuid.uuid4().hex[:32]
    chunks = [
        _chunk(source_id, 0, "the mitochondria is the powerhouse of the cell", page_number=1),
        _chunk(source_id, 1, "photosynthesis converts sunlight into chemical energy", page_number=2),
    ]
    ChunkRepository().insert_many(client, chunks)

    result_ids = ChunkRepository().keyword_search(client, "document", source_id, "mitochondria powerhouse")

    assert result_ids[0] == chunks[0].id


def test_keyword_search_respects_page_window():
    apply_all()
    client = get_db_client()
    source_id = uuid.uuid4().hex[:32]
    chunks = [
        _chunk(source_id, 0, "energy energy energy metabolism", page_number=1),
        _chunk(source_id, 1, "energy energy energy metabolism", page_number=10),
    ]
    ChunkRepository().insert_many(client, chunks)

    result_ids = ChunkRepository().keyword_search(
        client, "document", source_id, "energy metabolism", page_number=1, page_window=2
    )

    assert result_ids == [chunks[0].id]
```

- [ ] **Step 3: Run test to verify it fails**

Run: `pytest tests/app/retrieval/test_repository.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.retrieval.repository'`

- [ ] **Step 4: Write minimal implementation**

```python
# backend/app/retrieval/constant.py
SCHEMA_NAME = "public"
CHUNKS_TABLE = f"{SCHEMA_NAME}.chunks"
```

```python
# backend/app/retrieval/enum.py
from enum import Enum


class SourceType(str, Enum):
    DOCUMENT = "document"
    VIDEO = "video"
```

```python
# backend/app/retrieval/schema.py
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class ChunkSchema:
    id: str
    source_type: str
    source_id: str
    position: int
    text: str
    page_number: Optional[int] = None
    timestamp_seconds: Optional[float] = None
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None
```

```python
# backend/app/retrieval/repository.py
from typing import Optional

from app.retrieval.constant import CHUNKS_TABLE
from app.retrieval.schema import ChunkSchema


def _row_to_dict(cols: list[str], row: tuple) -> dict:
    return dict(zip(cols, row))


def _dict_to_chunk(r: dict) -> ChunkSchema:
    return ChunkSchema(
        id=r["id"],
        source_type=r["source_type"],
        source_id=r["source_id"],
        position=r["position"],
        text=r["text"],
        page_number=r.get("page_number"),
        timestamp_seconds=float(r["timestamp_seconds"]) if r.get("timestamp_seconds") is not None else None,
        created_by=r.get("created_by"),
        updated_by=r.get("updated_by"),
        created_at=r.get("created_at"),
        updated_at=r.get("updated_at"),
        deleted_at=r.get("deleted_at"),
    )


class ChunkRepository:
    def insert_many(self, client, chunks: list[ChunkSchema]) -> None:
        for c in chunks:
            client.execute(
                f"""
                INSERT INTO {CHUNKS_TABLE}
                    (id, source_type, source_id, position, page_number, timestamp_seconds, text, search_vector, created_by, updated_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s, to_tsvector('english', %s), %s, %s)
                """,
                [c.id, c.source_type, c.source_id, c.position, c.page_number, c.timestamp_seconds,
                 c.text, c.text, c.created_by, c.updated_by],
            )

    def get_by_ids(self, client, ids: list[str]) -> list[ChunkSchema]:
        if not ids:
            return []
        placeholders = ",".join(["%s"] * len(ids))
        sql = f"SELECT * FROM {CHUNKS_TABLE} WHERE id IN ({placeholders}) AND deleted_at IS NULL"
        cols, rows = client.fetch(sql, ids)
        return [_dict_to_chunk(_row_to_dict(cols, row)) for row in rows]

    def keyword_search(
        self,
        client,
        source_type: str,
        source_id: str,
        query: str,
        limit: int = 10,
        page_number: Optional[int] = None,
        page_window: Optional[int] = None,
    ) -> list[str]:
        conditions = [
            "source_type = %s", "source_id = %s", "deleted_at IS NULL",
            "search_vector @@ plainto_tsquery('english', %s)",
        ]
        params: list = [source_type, source_id, query]
        if page_number is not None and page_window is not None:
            conditions.append("page_number BETWEEN %s AND %s")
            params += [page_number - page_window, page_number + page_window]
        elif page_number is not None:
            conditions.append("page_number = %s")
            params.append(page_number)

        sql = f"""
            SELECT id FROM {CHUNKS_TABLE}
            WHERE {' AND '.join(conditions)}
            ORDER BY ts_rank(search_vector, plainto_tsquery('english', %s)) DESC
            LIMIT %s
        """
        params += [query, limit]
        _, rows = client.fetch(sql, params)
        return [row[0] for row in rows]
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/app/retrieval/test_repository.py -v`
Expected: 3 passed.

- [ ] **Step 6: Commit**

```bash
git add backend/migrations/0003_create_chunks.sql backend/app/retrieval backend/tests/app/retrieval
git commit -m "feat(backend): add chunks table and ChunkRepository (retrieval storage layer)"
```

---

### Task 3: Retrieval service (HyDE + RRF hybrid search) + routes

**Files:**
- Create: `backend/app/retrieval/service.py`
- Create: `backend/api/v1/retrieval/__init__.py` (empty), `request.py`, `response.py`, `routes.py`
- Modify: `backend/api/v1/router.py`
- Test: `backend/tests/app/retrieval/test_service.py`, `backend/tests/api/retrieval/__init__.py` (empty), `test_routes.py`

**Interfaces:**
- Consumes: `ChunkRepository` (Task 2), `app.llm.registry.get_provider`/`app.llm.base.{ChatMessage, LLMError}` (Task 1), `app.vectorstore.store.VectorStore` (Phase 1, unchanged — scope filtering is done in Python on returned metadata, not pushed into Chroma's `where` syntax, to avoid depending on version-specific Chroma filter operators and to keep Phase 1's `VectorStore` interface untouched).
- Produces: `RetrievalHit` dataclass (`chunk_id`, `text`, `page_number`, `timestamp_seconds`); `RetrievalService.hybrid_search(client, source_type, source_id, query, n_results=5, page_number=None, page_window=None, provider_name="ollama") -> list[RetrievalHit]`. `POST /api/v1/retrieval/search`. Task 6/9's ingestion services also call `VectorStore(source_id=f"{source_type}_{source_id}")` with this exact naming convention — record it here since Task 3 is the first place it's used.

- [ ] **Step 1: Write the failing test for the RRF merge helper (pure, deterministic, no live calls)**

```python
# backend/tests/app/retrieval/test_service.py
from app.retrieval.service import _rrf_merge


def test_rrf_merge_prefers_ids_ranked_high_in_both_lists():
    vector_ranked = ["a", "b", "c"]
    keyword_ranked = ["b", "a", "c"]

    merged = _rrf_merge(vector_ranked, keyword_ranked)

    assert merged[0] in ("a", "b")
    assert set(merged) == {"a", "b", "c"}


def test_rrf_merge_handles_empty_list():
    assert _rrf_merge(["a", "b"], []) == ["a", "b"]
    assert _rrf_merge([], []) == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/app/retrieval/test_service.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.retrieval.service'`

- [ ] **Step 3: Write the retrieval service**

```python
# backend/app/retrieval/service.py
from dataclasses import dataclass
from typing import Optional

from app.llm.base import ChatMessage
from app.llm.registry import get_provider
from app.retrieval.repository import ChunkRepository
from app.vectorstore.store import VectorStore

RRF_K = 60


def _rrf_merge(*ranked_id_lists: list[str]) -> list[str]:
    scores: dict[str, float] = {}
    for ranked_ids in ranked_id_lists:
        for rank, chunk_id in enumerate(ranked_ids, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (RRF_K + rank)
    return sorted(scores, key=lambda cid: scores[cid], reverse=True)


@dataclass
class RetrievalHit:
    chunk_id: str
    text: str
    page_number: Optional[int]
    timestamp_seconds: Optional[float]


class RetrievalService:
    def __init__(self) -> None:
        self._repo = ChunkRepository()

    def hybrid_search(
        self,
        client,
        source_type: str,
        source_id: str,
        query: str,
        n_results: int = 5,
        page_number: Optional[int] = None,
        page_window: Optional[int] = None,
        provider_name: str = "ollama",
    ) -> list["RetrievalHit"]:
        hyde_provider = get_provider(provider_name)
        hyde_answer = hyde_provider.complete(
            [ChatMessage(role="user", content=f"Write a short hypothetical answer to this question: {query}")]
        ).text

        vector_store = VectorStore(source_id=f"{source_type}_{source_id}")
        overfetch = max(n_results * 4, 10)
        vector_hits = vector_store.query(query_text=hyde_answer, n_results=overfetch)
        if page_number is not None:
            lo = page_number - (page_window or 0)
            hi = page_number + (page_window or 0)
            vector_hits = [
                h for h in vector_hits
                if h.get("metadata") and h["metadata"].get("page_number") is not None
                and lo <= h["metadata"]["page_number"] <= hi
            ]
        vector_ids = [h["id"] for h in vector_hits][: n_results * 2]

        keyword_ids = self._repo.keyword_search(
            client, source_type, source_id, query, limit=n_results * 2,
            page_number=page_number, page_window=page_window,
        )

        merged_ids = _rrf_merge(vector_ids, keyword_ids)[:n_results]
        chunks = self._repo.get_by_ids(client, merged_ids)
        chunks_by_id = {c.id: c for c in chunks}
        return [
            RetrievalHit(
                chunk_id=cid,
                text=chunks_by_id[cid].text,
                page_number=chunks_by_id[cid].page_number,
                timestamp_seconds=chunks_by_id[cid].timestamp_seconds,
            )
            for cid in merged_ids if cid in chunks_by_id
        ]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/app/retrieval/test_service.py -v`
Expected: 2 passed (these test only the pure `_rrf_merge` function, no live services needed).

- [ ] **Step 5: Write the failing route test (needs a real chunk + real embedding to search against)**

```python
# backend/tests/api/retrieval/test_routes.py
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
```

- [ ] **Step 6: Run test to verify it fails**

Run: `pytest tests/api/retrieval/test_routes.py -v`
Expected: FAIL — 404, route doesn't exist yet.

- [ ] **Step 7: Write the request/response schemas and route**

```python
# backend/api/v1/retrieval/request.py
from typing import Optional

from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    source_type: str
    source_id: str
    query: str = Field(min_length=1)
    n_results: int = Field(default=5, ge=1, le=50)
    page_number: Optional[int] = None
    page_window: Optional[int] = None

    model_config = {"from_attributes": True}
```

```python
# backend/api/v1/retrieval/response.py
from typing import Optional

from pydantic import BaseModel


class RetrievalHitResponse(BaseModel):
    chunk_id: str
    text: str
    page_number: Optional[int] = None
    timestamp_seconds: Optional[float] = None

    model_config = {"from_attributes": True}


class SearchResponse(BaseModel):
    hits: list[RetrievalHitResponse]

    model_config = {"from_attributes": True}
```

```python
# backend/api/v1/retrieval/routes.py
from typing import Annotated

from fastapi import APIRouter, Depends

from api.v1.retrieval.request import SearchRequest
from api.v1.retrieval.response import RetrievalHitResponse, SearchResponse
from app.retrieval.service import RetrievalService
from core.db import get_db_client
from core.utils.api_status_mapping import ApiResponse, ok

router = APIRouter(tags=["Retrieval"])
_service = RetrievalService()
DBClient = Annotated[object, Depends(get_db_client)]


@router.post(
    "/search",
    response_model=ApiResponse[SearchResponse],
    summary="Hybrid search within a source",
    description="Runs HyDE-assisted vector search and Postgres keyword search over a source's chunks, merged via Reciprocal Rank Fusion.",
)
def search(payload: SearchRequest, client: DBClient):
    hits = _service.hybrid_search(
        client,
        source_type=payload.source_type,
        source_id=payload.source_id,
        query=payload.query,
        n_results=payload.n_results,
        page_number=payload.page_number,
        page_window=payload.page_window,
    )
    response = SearchResponse(
        hits=[RetrievalHitResponse(chunk_id=h.chunk_id, text=h.text, page_number=h.page_number,
                                    timestamp_seconds=h.timestamp_seconds) for h in hits]
    )
    return ok(response, message="Search completed.")
```

Modify `backend/api/v1/router.py` — read current content first, then add:
```python
from fastapi import APIRouter

from api.v1.auth.routes import router as auth_router
from api.v1.health.routes import router as health_router
from api.v1.retrieval.routes import router as retrieval_router

api_router = APIRouter()
api_router.include_router(health_router, prefix="/health")
api_router.include_router(auth_router, prefix="/auth")
api_router.include_router(retrieval_router, prefix="/retrieval")
```

- [ ] **Step 8: Run test to verify it passes**

Run: `pytest tests/api/retrieval/test_routes.py -v`
Expected: 1 passed. Requires real local Ollama (HyDE generation + embeddings).

- [ ] **Step 9: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: all pass.

- [ ] **Step 10: Commit**

```bash
git add backend/app/retrieval/service.py backend/api/v1/retrieval backend/api/v1/router.py backend/tests/app/retrieval/test_service.py backend/tests/api/retrieval
git commit -m "feat(backend): add hybrid search (HyDE + RRF) service and /retrieval/search route"
```

---

### Task 4: `documents`/`tags`/`document_tags` tables

**Files:**
- Create: `backend/migrations/0004_create_documents.sql`

**Interfaces:**
- Produces: `public.documents`, `public.tags`, `public.document_tags` tables. Task 5's repository consumes these exact shapes.

- [ ] **Step 1: Write the migration**

```sql
-- backend/migrations/0004_create_documents.sql
CREATE TABLE IF NOT EXISTS public.documents (
    id VARCHAR(32) PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL,
    title VARCHAR(255) NOT NULL,
    filename VARCHAR(255) NOT NULL,
    page_count INTEGER,
    status VARCHAR(16) NOT NULL DEFAULT 'pending',
    created_by VARCHAR(64),
    updated_by VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS public.tags (
    id VARCHAR(32) PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL,
    name VARCHAR(100) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    UNIQUE (user_id, name)
);

CREATE TABLE IF NOT EXISTS public.document_tags (
    document_id VARCHAR(32) NOT NULL REFERENCES public.documents(id),
    tag_id VARCHAR(32) NOT NULL REFERENCES public.tags(id),
    PRIMARY KEY (document_id, tag_id)
);

CREATE INDEX IF NOT EXISTS documents_user_idx ON public.documents (user_id);
```

- [ ] **Step 2: Apply and verify**

Run: `python -m migrations.apply` from `backend/`
Expected: no errors. Verify: `python -c "from core.db import get_db_client; c=get_db_client(); print(c.fetch('SELECT to_regclass(%s)', ['public.documents']))"` prints a non-null result.

- [ ] **Step 3: Commit**

```bash
git add backend/migrations/0004_create_documents.sql
git commit -m "feat(backend): add documents/tags/document_tags tables"
```

---

### Task 5: `app/documents` storage layer (repository + tags)

**Files:**
- Create: `backend/app/documents/__init__.py` (empty), `constant.py`, `enum.py`, `schema.py`, `repository.py`
- Test: `backend/tests/app/documents/__init__.py` (empty), `test_repository.py`

**Interfaces:**
- Consumes: `core.utils.id.generate_id` (Task 1).
- Produces: `DocumentSchema`, `TagSchema` dataclasses; `DocumentRepository.insert(client, doc) -> DocumentSchema`, `.get_by_id(client, id) -> Optional[DocumentSchema]`, `.list_by_user(client, user_id) -> list[DocumentSchema]`, `.update_status(client, id, status, page_count=None) -> None`; `TagRepository.get_or_create(client, user_id, name) -> TagSchema`, `.assign(client, document_id, tag_id) -> None`, `.list_for_document(client, document_id) -> list[TagSchema]`. Task 6's ingestion service and Task 7's routes consume these exact names.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/app/documents/test_repository.py
import uuid

from app.documents.repository import DocumentRepository, TagRepository
from app.documents.schema import DocumentSchema
from core.db import get_db_client
from migrations.apply import apply_all


def test_insert_and_get_document():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    doc = DocumentSchema(id=uuid.uuid4().hex[:32], user_id=user_id, title="Bio 101", filename="bio101.pdf")

    inserted = DocumentRepository().insert(client, doc)
    fetched = DocumentRepository().get_by_id(client, inserted.id)

    assert fetched.title == "Bio 101"
    assert fetched.status == "pending"


def test_update_status_and_page_count():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    doc = DocumentSchema(id=uuid.uuid4().hex[:32], user_id=user_id, title="Bio 101", filename="bio101.pdf")
    DocumentRepository().insert(client, doc)

    DocumentRepository().update_status(client, doc.id, "ready", page_count=12)
    fetched = DocumentRepository().get_by_id(client, doc.id)

    assert fetched.status == "ready"
    assert fetched.page_count == 12


def test_list_by_user_excludes_other_users():
    apply_all()
    client = get_db_client()
    user_a = uuid.uuid4().hex[:32]
    user_b = uuid.uuid4().hex[:32]
    DocumentRepository().insert(client, DocumentSchema(id=uuid.uuid4().hex[:32], user_id=user_a, title="A", filename="a.pdf"))
    DocumentRepository().insert(client, DocumentSchema(id=uuid.uuid4().hex[:32], user_id=user_b, title="B", filename="b.pdf"))

    results = DocumentRepository().list_by_user(client, user_a)

    assert len(results) == 1
    assert results[0].title == "A"


def test_tag_get_or_create_and_assign():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    doc = DocumentSchema(id=uuid.uuid4().hex[:32], user_id=user_id, title="Bio 101", filename="bio101.pdf")
    DocumentRepository().insert(client, doc)

    tag = TagRepository().get_or_create(client, user_id, "biology")
    same_tag = TagRepository().get_or_create(client, user_id, "biology")
    TagRepository().assign(client, doc.id, tag.id)

    assert tag.id == same_tag.id
    tags = TagRepository().list_for_document(client, doc.id)
    assert [t.name for t in tags] == ["biology"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/app/documents/test_repository.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.documents.repository'`

- [ ] **Step 3: Write minimal implementation**

```python
# backend/app/documents/constant.py
SCHEMA_NAME = "public"
DOCUMENTS_TABLE = f"{SCHEMA_NAME}.documents"
TAGS_TABLE = f"{SCHEMA_NAME}.tags"
DOCUMENT_TAGS_TABLE = f"{SCHEMA_NAME}.document_tags"
```

```python
# backend/app/documents/enum.py
from enum import Enum


class DocumentStatus(str, Enum):
    PENDING = "pending"
    READY = "ready"
    FAILED = "failed"
```

```python
# backend/app/documents/schema.py
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class DocumentSchema:
    id: str
    user_id: str
    title: str
    filename: str
    page_count: Optional[int] = None
    status: str = "pending"
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None


@dataclass
class TagSchema:
    id: str
    user_id: str
    name: str
```

```python
# backend/app/documents/repository.py
from typing import Optional

from app.documents.constant import DOCUMENT_TAGS_TABLE, DOCUMENTS_TABLE, TAGS_TABLE
from app.documents.schema import DocumentSchema, TagSchema
from core.utils.id import generate_id


def _row_to_dict(cols: list[str], row: tuple) -> dict:
    return dict(zip(cols, row))


def _dict_to_document(r: dict) -> DocumentSchema:
    return DocumentSchema(
        id=r["id"], user_id=r["user_id"], title=r["title"], filename=r["filename"],
        page_count=r.get("page_count"), status=r["status"],
        created_by=r.get("created_by"), updated_by=r.get("updated_by"),
        created_at=r.get("created_at"), updated_at=r.get("updated_at"), deleted_at=r.get("deleted_at"),
    )


class DocumentRepository:
    def insert(self, client, doc: DocumentSchema) -> DocumentSchema:
        client.execute(
            f"""INSERT INTO {DOCUMENTS_TABLE} (id, user_id, title, filename, status, created_by, updated_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            [doc.id, doc.user_id, doc.title, doc.filename, doc.status, doc.created_by, doc.updated_by],
        )
        return self.get_by_id(client, doc.id)

    def get_by_id(self, client, id: str) -> Optional[DocumentSchema]:
        sql = f"SELECT * FROM {DOCUMENTS_TABLE} WHERE id = %s AND deleted_at IS NULL"
        cols, rows = client.fetch(sql, [id])
        if not rows:
            return None
        return _dict_to_document(_row_to_dict(cols, rows[0]))

    def list_by_user(self, client, user_id: str) -> list[DocumentSchema]:
        sql = f"SELECT * FROM {DOCUMENTS_TABLE} WHERE user_id = %s AND deleted_at IS NULL ORDER BY created_at DESC"
        cols, rows = client.fetch(sql, [user_id])
        return [_dict_to_document(_row_to_dict(cols, row)) for row in rows]

    def update_status(self, client, id: str, status: str, page_count: Optional[int] = None) -> None:
        client.execute(
            f"UPDATE {DOCUMENTS_TABLE} SET status = %s, page_count = COALESCE(%s, page_count), updated_at = now() WHERE id = %s",
            [status, page_count, id],
        )


class TagRepository:
    def get_or_create(self, client, user_id: str, name: str) -> TagSchema:
        cols, rows = client.fetch(
            f"SELECT * FROM {TAGS_TABLE} WHERE user_id = %s AND name = %s AND deleted_at IS NULL",
            [user_id, name],
        )
        if rows:
            row = dict(zip(cols, rows[0]))
            return TagSchema(id=row["id"], user_id=row["user_id"], name=row["name"])

        tag_id = generate_id()
        client.execute(f"INSERT INTO {TAGS_TABLE} (id, user_id, name) VALUES (%s, %s, %s)", [tag_id, user_id, name])
        return TagSchema(id=tag_id, user_id=user_id, name=name)

    def assign(self, client, document_id: str, tag_id: str) -> None:
        client.execute(
            f"INSERT INTO {DOCUMENT_TAGS_TABLE} (document_id, tag_id) VALUES (%s, %s) "
            f"ON CONFLICT (document_id, tag_id) DO NOTHING",
            [document_id, tag_id],
        )

    def list_for_document(self, client, document_id: str) -> list[TagSchema]:
        sql = f"""
            SELECT t.* FROM {TAGS_TABLE} t
            JOIN {DOCUMENT_TAGS_TABLE} dt ON dt.tag_id = t.id
            WHERE dt.document_id = %s AND t.deleted_at IS NULL
            ORDER BY t.name
        """
        cols, rows = client.fetch(sql, [document_id])
        return [TagSchema(id=r["id"], user_id=r["user_id"], name=r["name"]) for r in
                (dict(zip(cols, row)) for row in rows)]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/app/documents/test_repository.py -v`
Expected: 4 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/app/documents/constant.py backend/app/documents/enum.py backend/app/documents/schema.py backend/app/documents/repository.py backend/app/documents/__init__.py backend/tests/app/documents
git commit -m "feat(backend): add DocumentRepository and TagRepository"
```

---

### Task 6: PDF ingestion service (PyMuPDF page extraction → chunk → embed)

**Files:**
- Create: `backend/app/documents/service.py`
- Test: `backend/tests/app/documents/test_service.py`

**Interfaces:**
- Consumes: `DocumentRepository`/`TagRepository` (Task 5), `ChunkRepository`/`ChunkSchema` (Task 2), `VectorStore` (Phase 1) with the `f"document_{doc_id}"` collection naming convention established in Task 3, `core.utils.id.generate_id` (Task 1).
- Produces: `DocumentService.ingest_pdf(client, user_id, filename, pdf_bytes) -> DocumentSchema` — extracts text per page via PyMuPDF (real API: `pymupdf.open(stream=pdf_bytes, filetype="pdf")`, iterate `for page_num, page in enumerate(doc, start=1): page.get_text()`), skips blank pages, persists one `ChunkSchema` per non-blank page (`position` = page index, `page_number` = page number), embeds each chunk into Chroma via `VectorStore.add`, and sets the document's `status` to `"ready"` with the real `page_count` on success or `"failed"` on any extraction error — never leaves a document stuck at `"pending"`.

- [ ] **Step 1: Write the failing test**

Build a real minimal PDF in the test itself (via PyMuPDF, so the test has no external file dependency):

```python
# backend/tests/app/documents/test_service.py
import uuid

import pymupdf

from app.documents.repository import DocumentRepository
from app.documents.service import DocumentService
from core.db import get_db_client
from migrations.apply import apply_all


def _make_pdf_bytes(page_texts: list[str]) -> bytes:
    doc = pymupdf.open()
    for text in page_texts:
        page = doc.new_page()
        page.insert_text((72, 72), text)
    return doc.tobytes()


def test_ingest_pdf_creates_document_and_chunks_per_page():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    pdf_bytes = _make_pdf_bytes(["The mitochondria is the powerhouse of the cell.", "Photosynthesis converts light to energy."])

    document = DocumentService().ingest_pdf(client, user_id, "biology.pdf", pdf_bytes)

    assert document.status == "ready"
    assert document.page_count == 2

    fetched_doc = DocumentRepository().get_by_id(client, document.id)
    assert fetched_doc.status == "ready"

    # both pages became chunks with correct page numbers
    _, rows = client.fetch(
        "SELECT id, page_number FROM public.chunks WHERE source_type='document' AND source_id=%s ORDER BY position",
        [document.id],
    )
    assert len(rows) == 2
    assert [row[1] for row in rows] == [1, 2]


def test_ingest_pdf_marks_failed_on_corrupt_input():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]

    document = DocumentService().ingest_pdf(client, user_id, "corrupt.pdf", b"not a real pdf")

    assert document.status == "failed"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/app/documents/test_service.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.documents.service'`

- [ ] **Step 3: Write minimal implementation**

```python
# backend/app/documents/service.py
import pymupdf

from app.documents.repository import DocumentRepository
from app.documents.schema import DocumentSchema
from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.vectorstore.store import VectorStore
from core.utils.id import generate_id


class DocumentService:
    def __init__(self) -> None:
        self._documents = DocumentRepository()
        self._chunks = ChunkRepository()

    def ingest_pdf(self, client, user_id: str, filename: str, pdf_bytes: bytes) -> DocumentSchema:
        document = self._documents.insert(
            client, DocumentSchema(id=generate_id(), user_id=user_id, title=filename, filename=filename)
        )

        try:
            pages = self._extract_pages(pdf_bytes)
        except Exception:
            self._documents.update_status(client, document.id, "failed")
            return self._documents.get_by_id(client, document.id)

        chunks = []
        chunk_ids, chunk_texts, chunk_metadatas = [], [], []
        for position, (page_number, text) in enumerate(pages):
            chunk = ChunkSchema(
                id=generate_id(), source_type="document", source_id=document.id,
                position=position, page_number=page_number, text=text,
            )
            chunks.append(chunk)
            chunk_ids.append(chunk.id)
            chunk_texts.append(text)
            chunk_metadatas.append({"page_number": page_number})

        if chunks:
            self._chunks.insert_many(client, chunks)
            VectorStore(source_id=f"document_{document.id}").add(
                ids=chunk_ids, documents=chunk_texts, metadatas=chunk_metadatas
            )

        self._documents.update_status(client, document.id, "ready", page_count=len(pages))
        return self._documents.get_by_id(client, document.id)

    def _extract_pages(self, pdf_bytes: bytes) -> list[tuple[int, str]]:
        pages = []
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
            for page_number, page in enumerate(doc, start=1):
                text = page.get_text().strip()
                if text:
                    pages.append((page_number, text))
        return pages
```

Add `pymupdf>=1.24` to `backend/pyproject.toml`'s `dependencies` list.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/app/documents/test_service.py -v`
Expected: 2 passed. First test requires real local Ollama (embedding call inside `VectorStore.add`).

- [ ] **Step 5: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add backend/app/documents/service.py backend/tests/app/documents/test_service.py backend/pyproject.toml
git commit -m "feat(backend): add PDF ingestion service (PyMuPDF page extraction, chunk, embed)"
```

---

### Task 7: `api/v1/documents` routes

**Files:**
- Create: `backend/api/v1/documents/__init__.py` (empty), `request.py`, `response.py`, `routes.py`
- Modify: `backend/api/v1/router.py`
- Test: `backend/tests/api/documents/__init__.py` (empty), `test_routes.py`

**Interfaces:**
- Consumes: `DocumentService.ingest_pdf` (Task 6), `DocumentRepository`/`TagRepository` (Task 5), `get_current_user_id` (Phase 1, `core.security`).
- Produces: `POST /api/v1/documents/upload` (multipart file upload), `GET /api/v1/documents`, `GET /api/v1/documents/{id}`, `POST /api/v1/documents/{id}/tags`.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/api/documents/test_routes.py
import io
import uuid

import pymupdf
from fastapi.testclient import TestClient

from app.auth.repository import UserRepository
from app.auth.schema import UserSchema
from core.db import get_db_client
from core.security.jwt import create_access_token
from main import app
from migrations.apply import apply_all

client = TestClient(app)


def _make_pdf_bytes() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Mount Everest is the tallest mountain above sea level.")
    return doc.tobytes()


def _auth_header() -> dict:
    apply_all()
    db = get_db_client()
    user = UserRepository().insert(
        db, UserSchema(id=uuid.uuid4().hex[:32], email=f"doc-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    )
    token = create_access_token({"sub": user.id, "email": user.email})
    return {"Authorization": f"Bearer {token}"}


def test_upload_list_and_get_document():
    headers = _auth_header()
    files = {"file": ("everest.pdf", io.BytesIO(_make_pdf_bytes()), "application/pdf")}

    upload_response = client.post("/api/v1/documents/upload", headers=headers, files=files)
    assert upload_response.status_code == 201
    doc_id = upload_response.json()["data"]["id"]
    assert upload_response.json()["data"]["status"] == "ready"

    list_response = client.get("/api/v1/documents", headers=headers)
    assert any(d["id"] == doc_id for d in list_response.json()["data"])

    get_response = client.get(f"/api/v1/documents/{doc_id}", headers=headers)
    assert get_response.status_code == 200
    assert get_response.json()["data"]["id"] == doc_id


def test_get_nonexistent_document_returns_404():
    headers = _auth_header()
    response = client.get("/api/v1/documents/not-a-real-id", headers=headers)
    assert response.status_code == 404


def test_assign_tag_to_document():
    headers = _auth_header()
    files = {"file": ("everest.pdf", io.BytesIO(_make_pdf_bytes()), "application/pdf")}
    doc_id = client.post("/api/v1/documents/upload", headers=headers, files=files).json()["data"]["id"]

    response = client.post(f"/api/v1/documents/{doc_id}/tags", headers=headers, json={"name": "geography"})

    assert response.status_code == 200
    assert "geography" in response.json()["data"]["tags"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/api/documents/test_routes.py -v`
Expected: FAIL — 404, routes don't exist yet.

- [ ] **Step 3: Write the request/response schemas and routes**

```python
# backend/api/v1/documents/request.py
from pydantic import BaseModel, Field


class AssignTagRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)

    model_config = {"from_attributes": True}
```

```python
# backend/api/v1/documents/response.py
from typing import Optional

from pydantic import BaseModel


class DocumentResponse(BaseModel):
    id: str
    title: str
    filename: str
    page_count: Optional[int] = None
    status: str

    model_config = {"from_attributes": True}


class DocumentTagsResponse(BaseModel):
    document_id: str
    tags: list[str]

    model_config = {"from_attributes": True}
```

```python
# backend/api/v1/documents/routes.py
from typing import Annotated

from fastapi import APIRouter, Depends, UploadFile

from api.v1.documents.request import AssignTagRequest
from api.v1.documents.response import DocumentResponse, DocumentTagsResponse
from app.documents.repository import DocumentRepository, TagRepository
from app.documents.service import DocumentService
from core.db import get_db_client
from core.security import get_current_user_id
from core.utils.api_status_mapping import ApiResponse, created, not_found, ok

router = APIRouter(tags=["Documents"])
_service = DocumentService()
_documents = DocumentRepository()
_tags = TagRepository()
DBClient = Annotated[object, Depends(get_db_client)]
CurrentUserId = Annotated[str, Depends(get_current_user_id)]


def _to_response(doc) -> DocumentResponse:
    return DocumentResponse(id=doc.id, title=doc.title, filename=doc.filename, page_count=doc.page_count, status=doc.status)


@router.post(
    "/upload",
    response_model=ApiResponse[DocumentResponse],
    status_code=201,
    summary="Upload a PDF",
    description="Uploads a PDF, extracts text page by page, chunks and embeds it for retrieval.",
)
def upload(file: UploadFile, client: DBClient, user_id: CurrentUserId):
    pdf_bytes = file.file.read()
    document = _service.ingest_pdf(client, user_id, file.filename, pdf_bytes)
    return created(_to_response(document), message="Document uploaded.")


@router.get(
    "",
    response_model=ApiResponse[list[DocumentResponse]],
    summary="List my documents",
    description="Returns all documents owned by the current user.",
)
def list_documents(client: DBClient, user_id: CurrentUserId):
    docs = _documents.list_by_user(client, user_id)
    return ok([_to_response(d) for d in docs], message="Documents retrieved.")


@router.get(
    "/{document_id}",
    response_model=ApiResponse[DocumentResponse],
    summary="Get a document",
    description="Returns a single document by id.",
)
def get_document(document_id: str, client: DBClient, user_id: CurrentUserId):
    doc = _documents.get_by_id(client, document_id)
    if doc is None:
        raise not_found("Document not found.")
    return ok(_to_response(doc), message="Document retrieved.")


@router.post(
    "/{document_id}/tags",
    response_model=ApiResponse[DocumentTagsResponse],
    summary="Assign a tag to a document",
    description="Creates the tag if it doesn't exist for this user, then assigns it to the document.",
)
def assign_tag(document_id: str, payload: AssignTagRequest, client: DBClient, user_id: CurrentUserId):
    doc = _documents.get_by_id(client, document_id)
    if doc is None:
        raise not_found("Document not found.")
    tag = _tags.get_or_create(client, user_id, payload.name)
    _tags.assign(client, document_id, tag.id)
    tags = _tags.list_for_document(client, document_id)
    return ok(DocumentTagsResponse(document_id=document_id, tags=[t.name for t in tags]), message="Tag assigned.")
```

Modify `backend/api/v1/router.py` — add the documents router:
```python
from fastapi import APIRouter

from api.v1.auth.routes import router as auth_router
from api.v1.documents.routes import router as documents_router
from api.v1.health.routes import router as health_router
from api.v1.retrieval.routes import router as retrieval_router

api_router = APIRouter()
api_router.include_router(health_router, prefix="/health")
api_router.include_router(auth_router, prefix="/auth")
api_router.include_router(retrieval_router, prefix="/retrieval")
api_router.include_router(documents_router, prefix="/documents")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/api/documents/test_routes.py -v`
Expected: 3 passed.

- [ ] **Step 5: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add backend/api/v1/documents backend/api/v1/router.py backend/tests/api/documents
git commit -m "feat(backend): add documents routes (upload/list/get/tags)"
```

---

### Task 8: `videos` table

**Files:**
- Create: `backend/migrations/0005_create_videos.sql`

**Interfaces:**
- Produces: `public.videos` table. Task 9's repository consumes this exact shape.

- [ ] **Step 1: Write the migration**

```sql
-- backend/migrations/0005_create_videos.sql
CREATE TABLE IF NOT EXISTS public.videos (
    id VARCHAR(32) PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL,
    url VARCHAR(512) NOT NULL,
    video_id VARCHAR(32) NOT NULL,
    title VARCHAR(255),
    status VARCHAR(16) NOT NULL DEFAULT 'pending',
    created_by VARCHAR(64),
    updated_by VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS videos_user_idx ON public.videos (user_id);
```

- [ ] **Step 2: Apply and verify**

Run: `python -m migrations.apply` from `backend/`
Expected: no errors.

- [ ] **Step 3: Commit**

```bash
git add backend/migrations/0005_create_videos.sql
git commit -m "feat(backend): add videos table"
```

---

### Task 9: `app/youtube` module (transcript fetch → chunk → embed)

**Files:**
- Create: `backend/app/youtube/__init__.py` (empty), `constant.py`, `enum.py`, `schema.py`, `repository.py`, `service.py`
- Test: `backend/tests/app/youtube/__init__.py` (empty), `test_repository.py`, `test_service.py`

**Interfaces:**
- Consumes: `ChunkRepository`/`ChunkSchema` (Task 2), `VectorStore` (Phase 1, `f"video_{video_row_id}"` naming), `core.utils.id.generate_id` (Task 1).
- Produces: `VideoSchema` dataclass; `VideoRepository.insert(client, video) -> VideoSchema`, `.get_by_id`, `.list_by_user`, `.update_status`; `YouTubeService.ingest_url(client, user_id, url) -> VideoSchema` (real API: `youtube_transcript_api.YouTubeTranscriptApi().fetch(video_id)`, groups consecutive snippets into ~60-second windows, persists one chunk per window with `timestamp_seconds` set to the window start, embeds via `VectorStore`).

- [ ] **Step 1: Write the failing repository test**

```python
# backend/tests/app/youtube/test_repository.py
import uuid

from app.youtube.repository import VideoRepository
from app.youtube.schema import VideoSchema
from core.db import get_db_client
from migrations.apply import apply_all


def test_insert_and_get_video():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    video = VideoSchema(id=uuid.uuid4().hex[:32], user_id=user_id, url="https://youtu.be/dQw4w9WgXcQ", video_id="dQw4w9WgXcQ")

    inserted = VideoRepository().insert(client, video)
    fetched = VideoRepository().get_by_id(client, inserted.id)

    assert fetched.video_id == "dQw4w9WgXcQ"
    assert fetched.status == "pending"


def test_update_status():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    video = VideoSchema(id=uuid.uuid4().hex[:32], user_id=user_id, url="https://youtu.be/dQw4w9WgXcQ", video_id="dQw4w9WgXcQ")
    VideoRepository().insert(client, video)

    VideoRepository().update_status(client, video.id, "ready", title="Never Gonna Give You Up")

    fetched = VideoRepository().get_by_id(client, video.id)
    assert fetched.status == "ready"
    assert fetched.title == "Never Gonna Give You Up"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/app/youtube/test_repository.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.youtube.repository'`

- [ ] **Step 3: Write the schema and repository**

```python
# backend/app/youtube/constant.py
SCHEMA_NAME = "public"
VIDEOS_TABLE = f"{SCHEMA_NAME}.videos"
```

```python
# backend/app/youtube/enum.py
from enum import Enum


class VideoStatus(str, Enum):
    PENDING = "pending"
    READY = "ready"
    FAILED = "failed"
```

```python
# backend/app/youtube/schema.py
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class VideoSchema:
    id: str
    user_id: str
    url: str
    video_id: str
    title: Optional[str] = None
    status: str = "pending"
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None
```

```python
# backend/app/youtube/repository.py
from typing import Optional

from app.youtube.constant import VIDEOS_TABLE
from app.youtube.schema import VideoSchema


def _dict_to_video(r: dict) -> VideoSchema:
    return VideoSchema(
        id=r["id"], user_id=r["user_id"], url=r["url"], video_id=r["video_id"], title=r.get("title"),
        status=r["status"], created_by=r.get("created_by"), updated_by=r.get("updated_by"),
        created_at=r.get("created_at"), updated_at=r.get("updated_at"), deleted_at=r.get("deleted_at"),
    )


class VideoRepository:
    def insert(self, client, video: VideoSchema) -> VideoSchema:
        client.execute(
            f"""INSERT INTO {VIDEOS_TABLE} (id, user_id, url, video_id, title, status, created_by, updated_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            [video.id, video.user_id, video.url, video.video_id, video.title, video.status,
             video.created_by, video.updated_by],
        )
        return self.get_by_id(client, video.id)

    def get_by_id(self, client, id: str) -> Optional[VideoSchema]:
        cols, rows = client.fetch(f"SELECT * FROM {VIDEOS_TABLE} WHERE id = %s AND deleted_at IS NULL", [id])
        if not rows:
            return None
        return _dict_to_video(dict(zip(cols, rows[0])))

    def list_by_user(self, client, user_id: str) -> list[VideoSchema]:
        cols, rows = client.fetch(
            f"SELECT * FROM {VIDEOS_TABLE} WHERE user_id = %s AND deleted_at IS NULL ORDER BY created_at DESC",
            [user_id],
        )
        return [_dict_to_video(dict(zip(cols, row))) for row in rows]

    def update_status(self, client, id: str, status: str, title: Optional[str] = None) -> None:
        client.execute(
            f"UPDATE {VIDEOS_TABLE} SET status = %s, title = COALESCE(%s, title), updated_at = now() WHERE id = %s",
            [status, title, id],
        )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/app/youtube/test_repository.py -v`
Expected: 2 passed.

- [ ] **Step 5: Write the failing service test**

This test does NOT hit the real YouTube network (transcripts can disappear/change and would make CI flaky) — it tests the pure windowing helper directly, matching the project's existing pattern of unit-testing pure helpers deterministically (see Task 3's `_rrf_merge` test) while reserving live-network verification for Task 14's manual end-to-end pass.

```python
# backend/tests/app/youtube/test_service.py
from app.youtube.service import _extract_video_id, _group_into_windows


class _FakeSnippet:
    def __init__(self, start: float, text: str) -> None:
        self.start = start
        self.text = text


def test_extract_video_id_from_watch_url():
    assert _extract_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"


def test_extract_video_id_from_short_url():
    assert _extract_video_id("https://youtu.be/dQw4w9WgXcQ") == "dQw4w9WgXcQ"


def test_group_into_windows_splits_on_60_seconds():
    snippets = [_FakeSnippet(0, "hello"), _FakeSnippet(30, "world"), _FakeSnippet(65, "next window")]

    windows = _group_into_windows(snippets, window_seconds=60)

    assert len(windows) == 2
    assert windows[0] == (0, "hello world")
    assert windows[1] == (65, "next window")
```

- [ ] **Step 6: Run test to verify it fails**

Run: `pytest tests/app/youtube/test_service.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.youtube.service'`

- [ ] **Step 7: Write the service**

```python
# backend/app/youtube/service.py
from urllib.parse import parse_qs, urlparse

from youtube_transcript_api import YouTubeTranscriptApi

from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.vectorstore.store import VectorStore
from app.youtube.repository import VideoRepository
from app.youtube.schema import VideoSchema
from core.utils.id import generate_id


def _extract_video_id(url: str) -> str:
    parsed = urlparse(url)
    if parsed.hostname in ("youtu.be",):
        return parsed.path.lstrip("/")
    query = parse_qs(parsed.query)
    if "v" in query:
        return query["v"][0]
    raise ValueError(f"Could not extract a video id from URL: {url}")


def _group_into_windows(snippets, window_seconds: float = 60) -> list[tuple[float, str]]:
    windows: list[tuple[float, str]] = []
    current_texts: list[str] = []
    window_start = None
    for snippet in snippets:
        if window_start is None:
            window_start = snippet.start
        if snippet.start - window_start >= window_seconds and current_texts:
            windows.append((window_start, " ".join(current_texts)))
            current_texts = []
            window_start = snippet.start
        current_texts.append(snippet.text)
    if current_texts:
        windows.append((window_start, " ".join(current_texts)))
    return windows


class YouTubeService:
    def __init__(self) -> None:
        self._videos = VideoRepository()
        self._chunks = ChunkRepository()

    def ingest_url(self, client, user_id: str, url: str) -> VideoSchema:
        video_id = _extract_video_id(url)
        video = self._videos.insert(
            client, VideoSchema(id=generate_id(), user_id=user_id, url=url, video_id=video_id)
        )

        try:
            transcript = YouTubeTranscriptApi().fetch(video_id)
            windows = _group_into_windows(list(transcript))
        except Exception:
            self._videos.update_status(client, video.id, "failed")
            return self._videos.get_by_id(client, video.id)

        chunks, chunk_ids, chunk_texts, chunk_metadatas = [], [], [], []
        for position, (start_seconds, text) in enumerate(windows):
            chunk = ChunkSchema(
                id=generate_id(), source_type="video", source_id=video.id,
                position=position, timestamp_seconds=start_seconds, text=text,
            )
            chunks.append(chunk)
            chunk_ids.append(chunk.id)
            chunk_texts.append(text)
            chunk_metadatas.append({"timestamp_seconds": start_seconds})

        if chunks:
            self._chunks.insert_many(client, chunks)
            VectorStore(source_id=f"video_{video.id}").add(
                ids=chunk_ids, documents=chunk_texts, metadatas=chunk_metadatas
            )

        self._videos.update_status(client, video.id, "ready")
        return self._videos.get_by_id(client, video.id)
```

Add `youtube-transcript-api>=1.0` to `backend/pyproject.toml`'s `dependencies` list.

- [ ] **Step 8: Run test to verify it passes**

Run: `pytest tests/app/youtube/test_service.py -v`
Expected: 3 passed (pure helpers, no network).

- [ ] **Step 9: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: all pass.

- [ ] **Step 10: Commit**

```bash
git add backend/app/youtube backend/tests/app/youtube backend/pyproject.toml
git commit -m "feat(backend): add YouTube transcript ingestion (fetch, time-window chunk, embed)"
```

---

### Task 10: `api/v1/youtube` routes

**Files:**
- Create: `backend/api/v1/youtube/__init__.py` (empty), `request.py`, `response.py`, `routes.py`
- Modify: `backend/api/v1/router.py`
- Test: `backend/tests/api/youtube/__init__.py` (empty), `test_routes.py`

**Interfaces:**
- Consumes: `YouTubeService.ingest_url` (Task 9), `VideoRepository` (Task 9), `get_current_user_id` (Phase 1).
- Produces: `POST /api/v1/youtube`, `GET /api/v1/youtube`, `GET /api/v1/youtube/{id}`.

- [ ] **Step 1: Write the failing test**

This test uses a real network call to a stable, long-published video known to have captions — matching the project's "real, no mocking" testing philosophy used throughout Phase 0/1 for live external services (Ollama). If the transcript fetch fails for environmental reasons (network, YouTube blocking the request), the route's own `status="failed"` handling (Task 9) means the assertion on `status_code == 201` still passes since the row was created; the status-specific assertion is marked to tolerate either outcome so this test isn't flaky in a network-restricted environment, while still exercising the full route path for real.

```python
# backend/tests/api/youtube/test_routes.py
import uuid

from fastapi.testclient import TestClient

from app.auth.repository import UserRepository
from app.auth.schema import UserSchema
from core.db import get_db_client
from core.security.jwt import create_access_token
from main import app
from migrations.apply import apply_all

client = TestClient(app)


def _auth_header() -> dict:
    apply_all()
    db = get_db_client()
    user = UserRepository().insert(
        db, UserSchema(id=uuid.uuid4().hex[:32], email=f"yt-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    )
    token = create_access_token({"sub": user.id, "email": user.email})
    return {"Authorization": f"Bearer {token}"}


def test_submit_list_and_get_video():
    headers = _auth_header()

    submit_response = client.post(
        "/api/v1/youtube", headers=headers, json={"url": "https://www.youtube.com/watch?v=jNQXAC9IVRw"}
    )
    assert submit_response.status_code == 201
    video_id = submit_response.json()["data"]["id"]
    assert submit_response.json()["data"]["status"] in ("ready", "failed")

    list_response = client.get("/api/v1/youtube", headers=headers)
    assert any(v["id"] == video_id for v in list_response.json()["data"])

    get_response = client.get(f"/api/v1/youtube/{video_id}", headers=headers)
    assert get_response.status_code == 200


def test_get_nonexistent_video_returns_404():
    headers = _auth_header()
    response = client.get("/api/v1/youtube/not-a-real-id", headers=headers)
    assert response.status_code == 404


def test_cannot_get_another_users_video():
    headers_a = _auth_header()
    headers_b = _auth_header()
    submit_response = client.post(
        "/api/v1/youtube", headers=headers_a, json={"url": "https://www.youtube.com/watch?v=jNQXAC9IVRw"}
    )
    video_id = submit_response.json()["data"]["id"]

    response = client.get(f"/api/v1/youtube/{video_id}", headers=headers_b)

    assert response.status_code == 404
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/api/youtube/test_routes.py -v`
Expected: FAIL — 404, routes don't exist yet.

- [ ] **Step 3: Write the request/response schemas and routes**

```python
# backend/api/v1/youtube/request.py
from pydantic import BaseModel, Field


class SubmitVideoRequest(BaseModel):
    url: str = Field(min_length=1)

    model_config = {"from_attributes": True}
```

```python
# backend/api/v1/youtube/response.py
from typing import Optional

from pydantic import BaseModel


class VideoResponse(BaseModel):
    id: str
    url: str
    video_id: str
    title: Optional[str] = None
    status: str

    model_config = {"from_attributes": True}
```

```python
# backend/api/v1/youtube/routes.py
from typing import Annotated

from fastapi import APIRouter, Depends

from api.v1.youtube.request import SubmitVideoRequest
from api.v1.youtube.response import VideoResponse
from app.youtube.repository import VideoRepository
from app.youtube.service import YouTubeService
from core.db import get_db_client
from core.security import get_current_user_id
from core.utils.api_status_mapping import ApiResponse, created, not_found, ok

router = APIRouter(tags=["YouTube"])
_service = YouTubeService()
_videos = VideoRepository()
DBClient = Annotated[object, Depends(get_db_client)]
CurrentUserId = Annotated[str, Depends(get_current_user_id)]


def _to_response(video) -> VideoResponse:
    return VideoResponse(id=video.id, url=video.url, video_id=video.video_id, title=video.title, status=video.status)


@router.post(
    "",
    response_model=ApiResponse[VideoResponse],
    status_code=201,
    summary="Submit a YouTube URL",
    description="Fetches the video's transcript, chunks it into time windows, and embeds it for retrieval.",
)
def submit(payload: SubmitVideoRequest, client: DBClient, user_id: CurrentUserId):
    video = _service.ingest_url(client, user_id, payload.url)
    return created(_to_response(video), message="Video submitted.")


@router.get(
    "",
    response_model=ApiResponse[list[VideoResponse]],
    summary="List my videos",
    description="Returns all videos submitted by the current user.",
)
def list_videos(client: DBClient, user_id: CurrentUserId):
    videos = _videos.list_by_user(client, user_id)
    return ok([_to_response(v) for v in videos], message="Videos retrieved.")


@router.get(
    "/{video_row_id}",
    response_model=ApiResponse[VideoResponse],
    summary="Get a video",
    description="Returns a single submitted video by id.",
)
def get_video(video_row_id: str, client: DBClient, user_id: CurrentUserId):
    video = _videos.get_by_id(client, video_row_id)
    if video is None or video.user_id != user_id:
        raise not_found("Video not found.")
    return ok(_to_response(video), message="Video retrieved.")
```

Modify `backend/api/v1/router.py` — add the youtube router:
```python
from fastapi import APIRouter

from api.v1.auth.routes import router as auth_router
from api.v1.documents.routes import router as documents_router
from api.v1.health.routes import router as health_router
from api.v1.retrieval.routes import router as retrieval_router
from api.v1.youtube.routes import router as youtube_router

api_router = APIRouter()
api_router.include_router(health_router, prefix="/health")
api_router.include_router(auth_router, prefix="/auth")
api_router.include_router(retrieval_router, prefix="/retrieval")
api_router.include_router(documents_router, prefix="/documents")
api_router.include_router(youtube_router, prefix="/youtube")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/api/youtube/test_routes.py -v`
Expected: 3 passed. Requires network access to youtube.com for the real transcript fetch.

- [ ] **Step 5: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add backend/api/v1/youtube backend/api/v1/router.py backend/tests/api/youtube
git commit -m "feat(backend): add YouTube routes (submit/list/get)"
```

---

### Task 11: `page_summaries` table + `app/study` module

**Files:**
- Create: `backend/migrations/0006_create_page_summaries.sql`
- Create: `backend/app/study/__init__.py` (empty), `constant.py`, `schema.py`, `repository.py`, `service.py`
- Test: `backend/tests/app/study/__init__.py` (empty), `test_repository.py`, `test_service.py`

**Interfaces:**
- Consumes: `ChunkRepository` (Task 2, to fetch the page's own chunk text — documents are chunked one-chunk-per-page in Task 6, so the study module reuses that chunk rather than re-extracting), `app.llm.registry.get_provider`/`ChatMessage`/`LLMError` (Task 1), `core.utils.id.generate_id` (Task 1).
- Produces: `PageSummarySchema` dataclass; `PageSummaryRepository.get(client, document_id, page_number) -> Optional[PageSummarySchema]`, `.insert(client, summary) -> PageSummarySchema`; `StudyService.get_or_generate(client, document_id, page_number, provider_name="ollama") -> PageSummarySchema` (returns the cached row if one exists, otherwise fetches the page's chunk text, asks the LLM for an explanation + key terms, persists, and returns it).

- [ ] **Step 1: Write the migration**

```sql
-- backend/migrations/0006_create_page_summaries.sql
CREATE TABLE IF NOT EXISTS public.page_summaries (
    id VARCHAR(32) PRIMARY KEY,
    document_id VARCHAR(32) NOT NULL REFERENCES public.documents(id),
    page_number INTEGER NOT NULL,
    explanation TEXT NOT NULL,
    key_terms TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (document_id, page_number)
);
```

Run: `python -m migrations.apply` from `backend/`.

- [ ] **Step 2: Write the failing repository test**

```python
# backend/tests/app/study/test_repository.py
import uuid

from app.documents.repository import DocumentRepository
from app.documents.schema import DocumentSchema
from app.study.repository import PageSummaryRepository
from app.study.schema import PageSummarySchema
from core.db import get_db_client
from migrations.apply import apply_all


def test_insert_and_get_page_summary():
    apply_all()
    client = get_db_client()
    doc = DocumentRepository().insert(
        client, DocumentSchema(id=uuid.uuid4().hex[:32], user_id=uuid.uuid4().hex[:32], title="Bio", filename="bio.pdf")
    )

    PageSummaryRepository().insert(
        client, PageSummarySchema(id=uuid.uuid4().hex[:32], document_id=doc.id, page_number=1,
                                    explanation="Explains cell energy.", key_terms="mitochondria, ATP")
    )
    fetched = PageSummaryRepository().get(client, doc.id, 1)

    assert fetched is not None
    assert fetched.explanation == "Explains cell energy."


def test_get_returns_none_when_not_cached():
    apply_all()
    client = get_db_client()
    assert PageSummaryRepository().get(client, "no-such-doc", 1) is None
```

- [ ] **Step 3: Run test to verify it fails**

Run: `pytest tests/app/study/test_repository.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.study.repository'`

- [ ] **Step 4: Write the schema and repository**

```python
# backend/app/study/constant.py
SCHEMA_NAME = "public"
PAGE_SUMMARIES_TABLE = f"{SCHEMA_NAME}.page_summaries"
```

```python
# backend/app/study/schema.py
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class PageSummarySchema:
    id: str
    document_id: str
    page_number: int
    explanation: str
    key_terms: str
    created_at: Optional[datetime] = None
```

```python
# backend/app/study/repository.py
from typing import Optional

from app.study.constant import PAGE_SUMMARIES_TABLE
from app.study.schema import PageSummarySchema


class PageSummaryRepository:
    def get(self, client, document_id: str, page_number: int) -> Optional[PageSummarySchema]:
        cols, rows = client.fetch(
            f"SELECT * FROM {PAGE_SUMMARIES_TABLE} WHERE document_id = %s AND page_number = %s",
            [document_id, page_number],
        )
        if not rows:
            return None
        r = dict(zip(cols, rows[0]))
        return PageSummarySchema(id=r["id"], document_id=r["document_id"], page_number=r["page_number"],
                                  explanation=r["explanation"], key_terms=r["key_terms"], created_at=r.get("created_at"))

    def insert(self, client, summary: PageSummarySchema) -> PageSummarySchema:
        client.execute(
            f"""INSERT INTO {PAGE_SUMMARIES_TABLE} (id, document_id, page_number, explanation, key_terms)
                VALUES (%s, %s, %s, %s, %s)""",
            [summary.id, summary.document_id, summary.page_number, summary.explanation, summary.key_terms],
        )
        return self.get(client, summary.document_id, summary.page_number)
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/app/study/test_repository.py -v`
Expected: 2 passed.

- [ ] **Step 6: Write the failing service test**

```python
# backend/tests/app/study/test_service.py
import uuid

from app.documents.repository import DocumentRepository
from app.documents.schema import DocumentSchema
from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.study.repository import PageSummaryRepository
from app.study.service import StudyService
from core.db import get_db_client
from migrations.apply import apply_all


def test_get_or_generate_creates_and_caches_summary():
    apply_all()
    client = get_db_client()
    doc = DocumentRepository().insert(
        client, DocumentSchema(id=uuid.uuid4().hex[:32], user_id=uuid.uuid4().hex[:32], title="Bio", filename="bio.pdf")
    )
    ChunkRepository().insert_many(client, [
        ChunkSchema(id=uuid.uuid4().hex[:32], source_type="document", source_id=doc.id,
                    position=0, page_number=1, text="The mitochondria is the powerhouse of the cell.")
    ])

    first = StudyService().get_or_generate(client, doc.id, 1)
    assert first.explanation
    assert first.key_terms

    cached = PageSummaryRepository().get(client, doc.id, 1)
    assert cached.id == first.id  # second call hits the cache, doesn't regenerate

    second = StudyService().get_or_generate(client, doc.id, 1)
    assert second.id == first.id
```

- [ ] **Step 7: Run test to verify it fails**

Run: `pytest tests/app/study/test_service.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.study.service'`

- [ ] **Step 8: Write the service**

```python
# backend/app/study/service.py
from typing import Optional

from app.llm.base import ChatMessage
from app.llm.registry import get_provider
from app.retrieval.repository import ChunkRepository
from app.study.repository import PageSummaryRepository
from app.study.schema import PageSummarySchema
from core.utils.id import generate_id

_PROMPT = (
    "Explain the following page in plain language for a student, then list its key terms.\n"
    "Respond in exactly this format:\n"
    "EXPLANATION:\n<your explanation>\n"
    "KEY_TERMS:\n<comma-separated key terms>\n\n"
    "Page text:\n{page_text}"
)


def _parse_completion(text: str) -> tuple[str, str]:
    marker = "KEY_TERMS:"
    if marker not in text:
        return text.replace("EXPLANATION:", "").strip(), ""
    explanation_part, key_terms_part = text.split(marker, 1)
    return explanation_part.replace("EXPLANATION:", "").strip(), key_terms_part.strip()


class StudyService:
    def __init__(self) -> None:
        self._summaries = PageSummaryRepository()
        self._chunks = ChunkRepository()

    def get_or_generate(
        self, client, document_id: str, page_number: int, provider_name: str = "ollama"
    ) -> Optional[PageSummarySchema]:
        cached = self._summaries.get(client, document_id, page_number)
        if cached is not None:
            return cached

        _, rows = client.fetch(
            "SELECT id FROM public.chunks WHERE source_type='document' AND source_id=%s AND page_number=%s AND deleted_at IS NULL",
            [document_id, page_number],
        )
        if not rows:
            return None
        chunks = self._chunks.get_by_ids(client, [rows[0][0]])
        page_text = chunks[0].text

        provider = get_provider(provider_name)
        completion = provider.complete([ChatMessage(role="user", content=_PROMPT.format(page_text=page_text))])
        explanation, key_terms = _parse_completion(completion.text)

        return self._summaries.insert(
            client, PageSummarySchema(id=generate_id(), document_id=document_id, page_number=page_number,
                                        explanation=explanation, key_terms=key_terms)
        )
```

- [ ] **Step 9: Run test to verify it passes**

Run: `pytest tests/app/study/test_service.py -v`
Expected: 1 passed. Requires real local Ollama.

- [ ] **Step 10: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: all pass.

- [ ] **Step 11: Commit**

```bash
git add backend/migrations/0006_create_page_summaries.sql backend/app/study backend/tests/app/study
git commit -m "feat(backend): add page_summaries table and StudyService (cached per-page explanation+key terms)"
```

---

### Task 12: `api/v1/study` routes

**Files:**
- Create: `backend/api/v1/study/__init__.py` (empty), `response.py`, `routes.py`
- Modify: `backend/api/v1/router.py`
- Test: `backend/tests/api/study/__init__.py` (empty), `test_routes.py`

**Interfaces:**
- Consumes: `StudyService.get_or_generate` (Task 11), `get_current_user_id` (Phase 1), `DocumentRepository.get_by_id` (Task 5, for the ownership check — see the route's `doc.user_id != user_id` guard, added proactively after Task 7 shipped an IDOR on the equivalent documents-by-id route).
- Produces: `GET /api/v1/study/{document_id}/pages/{page_number}`.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/api/study/test_routes.py
import io
import uuid

import pymupdf
from fastapi.testclient import TestClient

from app.auth.repository import UserRepository
from app.auth.schema import UserSchema
from core.db import get_db_client
from core.security.jwt import create_access_token
from main import app
from migrations.apply import apply_all

client = TestClient(app)


def _make_pdf_bytes() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "The mitochondria is the powerhouse of the cell.")
    return doc.tobytes()


def _auth_header() -> dict:
    apply_all()
    db = get_db_client()
    user = UserRepository().insert(
        db, UserSchema(id=uuid.uuid4().hex[:32], email=f"study-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    )
    token = create_access_token({"sub": user.id, "email": user.email})
    return {"Authorization": f"Bearer {token}"}


def test_get_page_summary_generates_then_caches():
    headers = _auth_header()
    files = {"file": ("bio.pdf", io.BytesIO(_make_pdf_bytes()), "application/pdf")}
    doc_id = client.post("/api/v1/documents/upload", headers=headers, files=files).json()["data"]["id"]

    first = client.get(f"/api/v1/study/{doc_id}/pages/1", headers=headers)
    assert first.status_code == 200
    assert first.json()["data"]["explanation"]

    second = client.get(f"/api/v1/study/{doc_id}/pages/1", headers=headers)
    assert second.json()["data"]["explanation"] == first.json()["data"]["explanation"]


def test_get_page_summary_for_missing_page_returns_404():
    headers = _auth_header()
    files = {"file": ("bio.pdf", io.BytesIO(_make_pdf_bytes()), "application/pdf")}
    doc_id = client.post("/api/v1/documents/upload", headers=headers, files=files).json()["data"]["id"]

    response = client.get(f"/api/v1/study/{doc_id}/pages/999", headers=headers)

    assert response.status_code == 404


def test_cannot_get_page_summary_for_another_users_document():
    headers_a = _auth_header()
    headers_b = _auth_header()
    files = {"file": ("bio.pdf", io.BytesIO(_make_pdf_bytes()), "application/pdf")}
    doc_id = client.post("/api/v1/documents/upload", headers=headers_a, files=files).json()["data"]["id"]

    response = client.get(f"/api/v1/study/{doc_id}/pages/1", headers=headers_b)

    assert response.status_code == 404
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/api/study/test_routes.py -v`
Expected: FAIL — 404, route doesn't exist yet.

- [ ] **Step 3: Write the response schema and route**

```python
# backend/api/v1/study/response.py
from pydantic import BaseModel


class PageSummaryResponse(BaseModel):
    document_id: str
    page_number: int
    explanation: str
    key_terms: str

    model_config = {"from_attributes": True}
```

```python
# backend/api/v1/study/routes.py
from typing import Annotated

from fastapi import APIRouter, Depends

from api.v1.study.response import PageSummaryResponse
from app.documents.repository import DocumentRepository
from app.study.service import StudyService
from core.db import get_db_client
from core.security import get_current_user_id
from core.utils.api_status_mapping import ApiResponse, not_found, ok

router = APIRouter(tags=["Study"])
_service = StudyService()
_documents = DocumentRepository()
DBClient = Annotated[object, Depends(get_db_client)]
CurrentUserId = Annotated[str, Depends(get_current_user_id)]


@router.get(
    "/{document_id}/pages/{page_number}",
    response_model=ApiResponse[PageSummaryResponse],
    summary="Get a page's AI explanation and key terms",
    description="Returns the cached explanation/key-terms for a document page, generating and caching it on first request.",
)
def get_page_summary(document_id: str, page_number: int, client: DBClient, user_id: CurrentUserId):
    doc = _documents.get_by_id(client, document_id)
    if doc is None or doc.user_id != user_id:
        raise not_found("Page not found for this document.")
    summary = _service.get_or_generate(client, document_id, page_number)
    if summary is None:
        raise not_found("Page not found for this document.")
    return ok(
        PageSummaryResponse(document_id=summary.document_id, page_number=summary.page_number,
                             explanation=summary.explanation, key_terms=summary.key_terms),
        message="Page summary retrieved.",
    )
```

Modify `backend/api/v1/router.py` — add the study router:
```python
from fastapi import APIRouter

from api.v1.auth.routes import router as auth_router
from api.v1.documents.routes import router as documents_router
from api.v1.health.routes import router as health_router
from api.v1.retrieval.routes import router as retrieval_router
from api.v1.study.routes import router as study_router
from api.v1.youtube.routes import router as youtube_router

api_router = APIRouter()
api_router.include_router(health_router, prefix="/health")
api_router.include_router(auth_router, prefix="/auth")
api_router.include_router(retrieval_router, prefix="/retrieval")
api_router.include_router(documents_router, prefix="/documents")
api_router.include_router(youtube_router, prefix="/youtube")
api_router.include_router(study_router, prefix="/study")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/api/study/test_routes.py -v`
Expected: 3 passed.

- [ ] **Step 5: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add backend/api/v1/study backend/api/v1/router.py backend/tests/api/study
git commit -m "feat(backend): add study routes (per-page explanation + key terms)"
```

---

### Task 13: End-to-end verification

**Files:** none created — verification only.

- [ ] **Step 1: Run the full backend suite from a clean state**

```bash
cd backend
python -m migrations.apply
pytest -v
```
Expected: all green (except any test genuinely dependent on external network flakiness, which should be individually investigated, not blanket-ignored).

- [ ] **Step 2: Manually verify the full ingest → retrieve → study flow against a live server**

```bash
uvicorn main:app --reload
```
In another shell — register, log in, upload a PDF, search it, get a page summary:
```bash
curl -X POST http://localhost:8000/api/v1/auth/register -H "Content-Type: application/json" -d "{\"email\":\"phase2-check@example.com\",\"password\":\"test-password\"}"
curl -X POST http://localhost:8000/api/v1/auth/login -H "Content-Type: application/json" -d "{\"email\":\"phase2-check@example.com\",\"password\":\"test-password\"}"
# copy access_token from the login response into TOKEN below
curl -X POST http://localhost:8000/api/v1/documents/upload -H "Authorization: Bearer TOKEN" -F "file=@/path/to/a/real.pdf"
# copy the returned document id into DOC_ID below
curl -X POST http://localhost:8000/api/v1/retrieval/search -H "Authorization: Bearer TOKEN" -H "Content-Type: application/json" -d "{\"source_type\":\"document\",\"source_id\":\"DOC_ID\",\"query\":\"<a real phrase from the PDF>\"}"
curl http://localhost:8000/api/v1/study/DOC_ID/pages/1 -H "Authorization: Bearer TOKEN"
```
Expected: search returns a hit whose text matches the uploaded PDF's real content; the study endpoint returns a real explanation. Stop the server after.

- [ ] **Step 3: Confirm no outstanding changes**

```bash
git status
```
If clean, Phase 2a is done. If not, stage and commit whatever remains with a message describing it.

---

## Self-Review Notes

- **Spec coverage:** the design spec's `app/documents`, `app/youtube`, `app/retrieval`, `app/study` modules map to Tasks 4-7, 8-10, 2-3, 11-12 respectively. Task 1 closes the design spec's explicit call-out that "Phase 1's LLM subsystem debt becomes load-bearing here."
- **Placeholder scan:** no TBD/TODO; every step has complete, runnable code.
- **Type/signature consistency:** `ChunkRepository`'s 3 methods (Task 2) are called identically by `RetrievalService` (Task 3), `DocumentService` (Task 6), and `YouTubeService` (Task 9). `VectorStore(source_id=...)`'s `f"{source_type}_{source_id}"` naming convention, established in Task 3, is used identically in Tasks 6 and 9. `get_provider(name) -> LLMProvider` (Task 1) is called identically by `RetrievalService` (Task 3) and `StudyService` (Task 11).
- **Scope check:** no chat/conversation code, no notes, no global search — those are Plan 2b, per the design spec's explicit two-group split. No persona logic, no dual-learner orchestration — also Plan 2b.
- **Phantom-API check:** PyMuPDF's `pymupdf.open(stream=..., filetype="pdf")` / `for page in doc` / `page.get_text()`, and `youtube_transcript_api`'s `YouTubeTranscriptApi().fetch(video_id)` returning snippet objects with `.start`/`.text`, were both verified against current library documentation via Context7 before being written into this plan, not recalled from training-data memory. `google.genai.errors.APIError` (Task 1's Gemini error wrapping) was verified the same way.
