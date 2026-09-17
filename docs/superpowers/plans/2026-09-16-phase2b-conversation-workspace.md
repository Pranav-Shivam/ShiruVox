# Phase 2b — Conversation & Workspace Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the conversation-side half of Phase 2 — threaded chat with personas and dual-learner mode, streaming SSE answers with citations, Markdown export, a TipTap notes workspace, and global cross-document search. This is the second dispatch group from the Phase 2 design spec, built on Plan 2a's completed ingestion/retrieval subsystem.

**Architecture:** `app/chat` owns `conversations`/`messages` and orchestrates the query flow (always runs HyDE-assisted hybrid search via `app/retrieval` + recent conversation history, no separate classifier call, per the design spec). `app/notes` is a small standalone module (one note per source). `app/search` is a thin wrapper reusing `app/retrieval`'s `RetrievalService` across all of a user's sources. Streaming requires extending Phase 1's `LLMProvider` with a real `stream()` method for all 4 providers — Phase 1 only ever implemented non-streaming `complete()`.

**Tech Stack:** FastAPI `StreamingResponse` (SSE, `text/event-stream`), real per-provider streaming APIs (OpenAI `chat.completions.create(stream=True)`, Anthropic `messages.stream()`, Gemini `generate_content_stream()`, Ollama `chat(stream=True)` — all verified via Context7, not recalled from training data), Postgres `JSONB` for citations (via psycopg3's `Json()` wrapper on write, native dict/list on read).

**Spec:** `docs/superpowers/specs/2026-09-16-phase2-document-youtube-rag-design.md`

## Global Constraints

- 2-part Postgres naming: every table is `public.<table>`, never 3-part.
- Route handlers use plain `def`, never `async def`.
- Every route returns the `ApiResponse[T]` envelope via `ok()`/`created()` — EXCEPT SSE streaming routes, which return a `StreamingResponse` directly (SSE has its own wire format, not JSON envelopes) and the Markdown export route, which returns `text/markdown` directly.
- Every route decorator has `summary=`/`description=`.
- Every table: soft-delete (`deleted_at`) + audit columns, except `messages` (append-only, no update/delete path in this plan) and `notes`' own update timestamp doubling as its only audit trail (single-writer, no `created_by`/`updated_by` needed since it's always the owning user).
- Repository writes use `execute()`, not `fetch()+RETURNING`. ID generation via `core.utils.id.generate_id()`.
- **Ownership checks are mandatory on every route that takes a resource id belonging to a user** (`conversation_id`, `note` lookups). Plan 2a shipped the same class of IDOR bug FOUR times (three on by-id routes, one on an unauthenticated search endpoint that nobody thought to check because it wasn't an obvious "by id" shape) before all four were caught and fixed. Every task in this plan that adds a route taking any such id includes the ownership check as a stated, non-optional step — not an afterthought.
- Real local Postgres 18 (database `shiruvox`, user/pass `postgres`/`postgres`), real Chroma, real local Ollama for every test — no mocking, matching the established pattern. `backend/conftest.py`'s truncate fixture (extended in Plan 2a's fix wave) must be extended again for this plan's new tables.
- Cloud LLM streaming paths stay `skipif`-gated on `get_settings()` (Phase 1's I21 fix pattern) — chat/dual-learner tests default to Ollama locally.
- Use this exact Python interpreter for every command: `C:\Users\prana\AppData\Local\Programs\Python\Python311\python.exe`. Run pytest from `E:\Work\Product\ShiruVox\backend`.
- Migrations are plain SQL files in `backend/migrations/`, applied via `python -m migrations.apply`.

---

### Task 1: Remove the dead `app/ingestion` abstraction

Phase 1 built `app/ingestion/base.py` (`Chunk`, `IngestionSource` ABC) anticipating a shared contract for Phase 2's document/YouTube sources. Neither `DocumentService` nor `YouTubeService` (Plan 2a) implements or imports it — a grep confirms its only consumers are its own tests. This plan adds no new ingestion source type either. Rather than leave a stale, misleading abstraction sitting unused next to the two services that quietly bypassed it, this task makes the explicit decision to delete it.

**Files:**
- Delete: `backend/app/ingestion/base.py`, `backend/app/ingestion/__init__.py`, `backend/app/ingestion/simple_text.py`
- Delete: `backend/tests/app/ingestion/` (entire directory — `test_ingest_to_vectorstore.py` and any others)

- [ ] **Step 1: Confirm nothing outside `app/ingestion` imports it**

Run: `grep -rn "app.ingestion" backend/ --include="*.py" | grep -v "^backend/app/ingestion" | grep -v "^backend/tests/app/ingestion"`
Expected: no output. If anything appears, stop and report it — do not delete until confirmed unused.

- [ ] **Step 2: Delete the module and its tests**

```bash
git rm -r backend/app/ingestion backend/tests/app/ingestion
```

- [ ] **Step 3: Run the full backend suite to confirm nothing broke**

Run: `pytest -v` from `backend/`
Expected: all pass, same count as before minus `app/ingestion`'s own tests.

- [ ] **Step 4: Commit**

```bash
git commit -m "chore(backend): remove unused app/ingestion abstraction

Neither DocumentService nor YouTubeService (Plan 2a) implemented or
imported IngestionSource/Chunk — its only consumers were its own
tests. Removing rather than leaving a stale abstraction that looks
load-bearing but isn't."
```

---

### Task 2: LLM streaming support (all 4 providers)

Extends Phase 1's `LLMProvider` with a real `stream()` method. Every real SDK call here was verified via Context7 against current documentation before being written into this plan — do not deviate from the exact call shapes shown.

**Files:**
- Modify: `backend/app/llm/base.py`, `openai_provider.py`, `anthropic_provider.py`, `gemini_provider.py`, `ollama_provider.py`
- Test: `backend/tests/app/llm/test_streaming.py`

**Interfaces:**
- Consumes: nothing new.
- Produces: `LLMProvider.stream(self, messages: list[ChatMessage], model: Optional[str] = None) -> Iterator[str]` (abstract, yields text chunks as they arrive; raises `LLMError` on any SDK failure, matching `complete()`'s existing error-wrapping). Task 5 (chat service) consumes this exact signature.

- [ ] **Step 1: Write the failing test (Ollama only needs to be live — it's the only provider guaranteed available)**

```python
# backend/tests/app/llm/test_streaming.py
import pytest

from app.llm.base import ChatMessage, LLMError
from app.llm.ollama_provider import OllamaProvider
from core.config import get_settings


def test_ollama_stream_yields_multiple_chunks():
    provider = OllamaProvider(host=get_settings().ollama_host)

    chunks = list(provider.stream([ChatMessage(role="user", content="Count from 1 to 5, one number per line.")]))

    assert len(chunks) >= 1
    assert isinstance(chunks[0], str)
    full_text = "".join(chunks)
    assert len(full_text) > 0


def test_ollama_stream_raises_llm_error_for_unknown_model():
    provider = OllamaProvider(host=get_settings().ollama_host)

    with pytest.raises(LLMError):
        list(provider.stream([ChatMessage(role="user", content="hi")], model="definitely-not-a-real-model-xyz"))
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/app/llm/test_streaming.py -v`
Expected: FAIL — `AttributeError: 'OllamaProvider' object has no attribute 'stream'`

- [ ] **Step 3: Add the abstract method to the base class**

```python
# backend/app/llm/base.py — add to the existing file, alongside ChatMessage/CompletionResult/LLMError/_ensure_text
from typing import Iterator


class LLMProvider(ABC):
    name: str
    default_model: str

    @abstractmethod
    def complete(self, messages: list[ChatMessage], model: Optional[str] = None) -> CompletionResult:
        """Send messages to the provider and return a single completion."""

    @abstractmethod
    def stream(self, messages: list[ChatMessage], model: Optional[str] = None) -> Iterator[str]:
        """Send messages to the provider and yield text chunks as they arrive."""
```

(This changes `LLMProvider` from having one abstract method to two — every existing provider subclass must implement `stream()` or it can no longer be instantiated. That's the point: this task makes streaming a first-class part of the interface, not optional.)

- [ ] **Step 4: Implement `stream()` for each provider**

```python
# backend/app/llm/ollama_provider.py — add this method to the existing OllamaProvider class
    def stream(self, messages: list[ChatMessage], model: Optional[str] = None) -> Iterator[str]:
        chosen_model = model or self.default_model
        try:
            for chunk in self._client.chat(
                model=chosen_model,
                messages=[{"role": m.role, "content": m.content} for m in messages],
                stream=True,
            ):
                if chunk.message.content:
                    yield chunk.message.content
        except ollama.ResponseError as exc:
            raise LLMError(f"Ollama streaming request failed: {exc}") from exc
```

Add `from typing import Iterator` to the top of `ollama_provider.py` if not already imported.

```python
# backend/app/llm/openai_provider.py — add this method to the existing OpenAIProvider class
    def stream(self, messages: list[ChatMessage], model: Optional[str] = None) -> Iterator[str]:
        chosen_model = model or self.default_model
        try:
            response_stream = self._client.chat.completions.create(
                model=chosen_model,
                messages=[{"role": m.role, "content": m.content} for m in messages],
                stream=True,
            )
            for chunk in response_stream:
                delta = chunk.choices[0].delta.content
                if delta:
                    yield delta
        except openai.OpenAIError as exc:
            raise LLMError(f"OpenAI streaming request failed: {exc}") from exc
```

Add `from typing import Iterator` to the top of `openai_provider.py` if not already imported.

```python
# backend/app/llm/anthropic_provider.py — add this method to the existing AnthropicProvider class
    def stream(self, messages: list[ChatMessage], model: Optional[str] = None) -> Iterator[str]:
        chosen_model = model or self.default_model
        system_parts = [m.content for m in messages if m.role == "system"]
        turns = [{"role": m.role, "content": m.content} for m in messages if m.role != "system"]
        kwargs = {"model": chosen_model, "max_tokens": 1024, "messages": turns}
        if system_parts:
            kwargs["system"] = "\n".join(system_parts)
        try:
            with self._client.messages.stream(**kwargs) as stream:
                for text in stream.text_stream:
                    yield text
        except anthropic.AnthropicError as exc:
            raise LLMError(f"Anthropic streaming request failed: {exc}") from exc
```

Add `from typing import Iterator` to the top of `anthropic_provider.py` if not already imported.

```python
# backend/app/llm/gemini_provider.py — add this method to the existing GeminiProvider class
    def stream(self, messages: list[ChatMessage], model: Optional[str] = None) -> Iterator[str]:
        chosen_model = model or self.default_model
        prompt = "\n\n".join(f"{m.role}: {m.content}" for m in messages)
        try:
            for chunk in self._client.models.generate_content_stream(model=chosen_model, contents=prompt):
                if chunk.text:
                    yield chunk.text
        except genai_errors.APIError as exc:
            raise LLMError(f"Gemini streaming request failed: {exc}") from exc
```

Add `from typing import Iterator` to the top of `gemini_provider.py` if not already imported (it already imports `genai_errors` from Task 1 of Plan 2a).

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/app/llm/test_streaming.py -v`
Expected: 2 passed. Requires real local Ollama.

- [ ] **Step 6: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: all pass — every existing `LLMProvider` subclass now has both `complete()` and `stream()`, so no subclass became un-instantiable.

- [ ] **Step 7: Commit**

```bash
git add backend/app/llm
git commit -m "feat(backend): add real streaming support to all 4 LLM providers"
```

---

### Task 3: `conversations`/`messages` tables

**Files:**
- Create: `backend/migrations/0007_create_conversations.sql`

**Interfaces:**
- Produces: `public.conversations` (one row per `(user_id, source_type, source_id)`, enforced by a UNIQUE constraint — matches the spec's "one thread per source" decision), `public.messages` (append-only, `citations JSONB`, `status` for streaming-failure visibility per the design's error-handling section).

- [ ] **Step 1: Write the migration**

```sql
-- backend/migrations/0007_create_conversations.sql
CREATE TABLE IF NOT EXISTS public.conversations (
    id VARCHAR(32) PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL,
    source_type VARCHAR(16) NOT NULL,
    source_id VARCHAR(32) NOT NULL,
    created_by VARCHAR(64),
    updated_by VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    UNIQUE (user_id, source_type, source_id)
);

CREATE TABLE IF NOT EXISTS public.messages (
    id VARCHAR(32) PRIMARY KEY,
    conversation_id VARCHAR(32) NOT NULL REFERENCES public.conversations(id),
    role VARCHAR(16) NOT NULL,
    persona_id VARCHAR(32),
    content TEXT NOT NULL,
    citations JSONB NOT NULL DEFAULT '[]',
    status VARCHAR(16) NOT NULL DEFAULT 'ok',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS messages_conversation_idx ON public.messages (conversation_id, created_at);
```

- [ ] **Step 2: Apply and verify**

Run: `python -m migrations.apply` from `backend/`
Expected: no errors. Verify: `python -c "from core.db import get_db_client; c=get_db_client(); print(c.fetch('SELECT to_regclass(%s)', ['public.messages']))"` prints a non-null result.

- [ ] **Step 3: Extend the test-cleanup fixture**

Modify `backend/conftest.py`'s `_cleanup_users_table` fixture's `tables` list (added in Plan 2a's final-review fix wave) to include `"public.messages"` and `"public.conversations"` alongside the existing 6 entries, BEFORE `"public.users"` in the list (messages references conversations references nothing else, so the existing `TRUNCATE ... CASCADE` handles ordering, but keep the list itself alphabetically-grouped-by-dependency for readability, matching the existing style — read the current file first to match its exact list formatting).

- [ ] **Step 4: Commit**

```bash
git add backend/migrations/0007_create_conversations.sql backend/conftest.py
git commit -m "feat(backend): add conversations/messages tables"
```

---

### Task 4: `app/chat` storage layer

**Files:**
- Create: `backend/app/chat/__init__.py` (empty), `constant.py`, `schema.py`, `repository.py`
- Test: `backend/tests/app/chat/__init__.py` (empty), `test_repository.py`

**Interfaces:**
- Consumes: `core.utils.id.generate_id` (Phase 1).
- Produces: `ConversationSchema`, `MessageSchema` dataclasses; `ConversationRepository.get_or_create(client, user_id, source_type, source_id) -> ConversationSchema`, `.get_by_id(client, id) -> Optional[ConversationSchema]`, `.list_by_user(client, user_id) -> list[ConversationSchema]`; `MessageRepository.insert(client, message) -> MessageSchema`, `.list_by_conversation(client, conversation_id, page=1, page_size=50) -> tuple[list[MessageSchema], int]` (returns `(items, total_count)` — this plan's first use of a real pagination pattern, closing part of Plan 2a's parked I12 finding for NEW code going forward, without retrofitting Plan 2a's existing list endpoints). Task 5's `ChatService` and Task 7's routes consume these exact names.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/app/chat/test_repository.py
import uuid

from app.chat.repository import ConversationRepository, MessageRepository
from app.chat.schema import MessageSchema
from core.db import get_db_client
from migrations.apply import apply_all


def test_get_or_create_is_idempotent_per_source():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    source_id = uuid.uuid4().hex[:32]

    first = ConversationRepository().get_or_create(client, user_id, "document", source_id)
    second = ConversationRepository().get_or_create(client, user_id, "document", source_id)

    assert first.id == second.id


def test_get_or_create_scopes_by_user():
    apply_all()
    client = get_db_client()
    source_id = uuid.uuid4().hex[:32]
    user_a = uuid.uuid4().hex[:32]
    user_b = uuid.uuid4().hex[:32]

    conv_a = ConversationRepository().get_or_create(client, user_a, "document", source_id)
    conv_b = ConversationRepository().get_or_create(client, user_b, "document", source_id)

    assert conv_a.id != conv_b.id


def test_insert_and_list_messages_paginated():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    source_id = uuid.uuid4().hex[:32]
    conv = ConversationRepository().get_or_create(client, user_id, "document", source_id)

    for i in range(3):
        MessageRepository().insert(
            client, MessageSchema(id=uuid.uuid4().hex[:32], conversation_id=conv.id, role="user", content=f"msg {i}")
        )

    items, total = MessageRepository().list_by_conversation(client, conv.id, page=1, page_size=2)

    assert total == 3
    assert len(items) == 2
    assert items[0].content == "msg 0"


def test_insert_message_with_citations_round_trips():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    source_id = uuid.uuid4().hex[:32]
    conv = ConversationRepository().get_or_create(client, user_id, "document", source_id)
    citations = [{"chunk_id": "abc123", "page_number": 2}]

    MessageRepository().insert(
        client, MessageSchema(id=uuid.uuid4().hex[:32], conversation_id=conv.id, role="assistant",
                                content="answer", citations=citations)
    )

    items, _ = MessageRepository().list_by_conversation(client, conv.id, page=1, page_size=10)

    assert items[0].citations == citations
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/app/chat/test_repository.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.chat.repository'`

- [ ] **Step 3: Write minimal implementation**

```python
# backend/app/chat/constant.py
SCHEMA_NAME = "public"
CONVERSATIONS_TABLE = f"{SCHEMA_NAME}.conversations"
MESSAGES_TABLE = f"{SCHEMA_NAME}.messages"

DEFAULT_PAGE_SIZE = 50
```

```python
# backend/app/chat/schema.py
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class ConversationSchema:
    id: str
    user_id: str
    source_type: str
    source_id: str
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None


@dataclass
class MessageSchema:
    id: str
    conversation_id: str
    role: str
    content: str
    persona_id: Optional[str] = None
    citations: list = None
    status: str = "ok"
    created_at: Optional[datetime] = None

    def __post_init__(self):
        if self.citations is None:
            self.citations = []
```

```python
# backend/app/chat/repository.py
from typing import Optional

from psycopg.types.json import Json

from app.chat.constant import CONVERSATIONS_TABLE, MESSAGES_TABLE
from app.chat.schema import ConversationSchema, MessageSchema
from core.utils.id import generate_id


def _dict_to_conversation(r: dict) -> ConversationSchema:
    return ConversationSchema(
        id=r["id"], user_id=r["user_id"], source_type=r["source_type"], source_id=r["source_id"],
        created_by=r.get("created_by"), updated_by=r.get("updated_by"),
        created_at=r.get("created_at"), updated_at=r.get("updated_at"), deleted_at=r.get("deleted_at"),
    )


def _dict_to_message(r: dict) -> MessageSchema:
    return MessageSchema(
        id=r["id"], conversation_id=r["conversation_id"], role=r["role"], content=r["content"],
        persona_id=r.get("persona_id"), citations=r.get("citations") or [], status=r["status"],
        created_at=r.get("created_at"),
    )


class ConversationRepository:
    def get_or_create(self, client, user_id: str, source_type: str, source_id: str) -> ConversationSchema:
        cols, rows = client.fetch(
            f"SELECT * FROM {CONVERSATIONS_TABLE} WHERE user_id=%s AND source_type=%s AND source_id=%s AND deleted_at IS NULL",
            [user_id, source_type, source_id],
        )
        if rows:
            return _dict_to_conversation(dict(zip(cols, rows[0])))

        conv_id = generate_id()
        client.execute(
            f"INSERT INTO {CONVERSATIONS_TABLE} (id, user_id, source_type, source_id, created_by, updated_by) "
            f"VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (user_id, source_type, source_id) DO NOTHING",
            [conv_id, user_id, source_type, source_id, user_id, user_id],
        )
        return self.get_or_create(client, user_id, source_type, source_id)

    def get_by_id(self, client, id: str) -> Optional[ConversationSchema]:
        cols, rows = client.fetch(f"SELECT * FROM {CONVERSATIONS_TABLE} WHERE id=%s AND deleted_at IS NULL", [id])
        if not rows:
            return None
        return _dict_to_conversation(dict(zip(cols, rows[0])))

    def list_by_user(self, client, user_id: str) -> list[ConversationSchema]:
        cols, rows = client.fetch(
            f"SELECT * FROM {CONVERSATIONS_TABLE} WHERE user_id=%s AND deleted_at IS NULL ORDER BY updated_at DESC",
            [user_id],
        )
        return [_dict_to_conversation(dict(zip(cols, row))) for row in rows]


class MessageRepository:
    def insert(self, client, message: MessageSchema) -> MessageSchema:
        client.execute(
            f"INSERT INTO {MESSAGES_TABLE} (id, conversation_id, role, persona_id, content, citations, status) "
            f"VALUES (%s, %s, %s, %s, %s, %s, %s)",
            [message.id, message.conversation_id, message.role, message.persona_id, message.content,
             Json(message.citations), message.status],
        )
        cols, rows = client.fetch(f"SELECT * FROM {MESSAGES_TABLE} WHERE id=%s", [message.id])
        return _dict_to_message(dict(zip(cols, rows[0])))

    def list_by_conversation(self, client, conversation_id: str, page: int = 1, page_size: int = 50) -> tuple[list[MessageSchema], int]:
        _, count_rows = client.fetch(
            f"SELECT COUNT(*) FROM {MESSAGES_TABLE} WHERE conversation_id=%s", [conversation_id]
        )
        total = count_rows[0][0]

        offset = (page - 1) * page_size
        cols, rows = client.fetch(
            f"SELECT * FROM {MESSAGES_TABLE} WHERE conversation_id=%s ORDER BY created_at ASC LIMIT %s OFFSET %s",
            [conversation_id, page_size, offset],
        )
        return [_dict_to_message(dict(zip(cols, row))) for row in rows], total
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/app/chat/test_repository.py -v`
Expected: 4 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/app/chat/constant.py backend/app/chat/schema.py backend/app/chat/repository.py backend/app/chat/__init__.py backend/tests/app/chat
git commit -m "feat(backend): add ConversationRepository and MessageRepository"
```

---

### Task 5: `app/chat` service — personas + single-persona query flow

**Files:**
- Create: `backend/app/chat/persona.py`, `backend/app/chat/service.py`
- Test: `backend/tests/app/chat/test_service.py`

**Interfaces:**
- Consumes: `ConversationRepository`/`MessageRepository` (Task 4), `RetrievalService.hybrid_search` (Plan 2a), `app.llm.registry.get_provider`/`ChatMessage`/`LLMError` (Phase 1/Task 2 of this plan), `core.utils.id.generate_id`.
- Produces: `PERSONAS: dict[str, Persona]` (hardcoded, per the design spec's decision — no DB table); `ChatService.send_message(client, user_id, source_type, source_id, content, persona_id=None, page_number=None, page_window=None, provider_name="ollama") -> Iterator[str]` — a generator that: gets-or-creates the conversation, persists the user's message immediately, runs `RetrievalService.hybrid_search` (always, per the design's "always do both" decision — no classifier), builds the prompt (persona system prompt or a plain default, retrieved chunks as context, last N messages of history), streams the LLM's reply via `provider.stream(...)`, yields each text chunk to the caller as it arrives, and once streaming completes persists the full accumulated text as the assistant's message with citations — or persists a `status="failed"` message with whatever partial text streamed if the LLM call raises `LLMError` mid-stream. Task 7's SSE route consumes this exact generator.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/app/chat/test_service.py
import uuid

from app.chat.repository import ConversationRepository, MessageRepository
from app.chat.service import ChatService
from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.vectorstore.store import VectorStore
from core.db import get_db_client
from migrations.apply import apply_all


def _seed_source_with_chunk(client, user_id: str, text: str) -> str:
    source_id = uuid.uuid4().hex[:32]
    chunk = ChunkSchema(id=uuid.uuid4().hex[:32], source_type="document", source_id=source_id, position=0,
                          page_number=1, text=text)
    ChunkRepository().insert_many(client, [chunk])
    VectorStore(source_id=f"document_{source_id}").add(ids=[chunk.id], documents=[text], metadatas=[{"page_number": 1}])
    return source_id


def test_send_message_streams_and_persists_both_messages():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    source_id = _seed_source_with_chunk(client, user_id, "The Eiffel Tower is located in Paris, France.")

    chunks = list(ChatService().send_message(client, user_id, "document", source_id, "Where is the Eiffel Tower?"))

    assert len(chunks) >= 1
    full_reply = "".join(chunks)
    assert len(full_reply) > 0

    conv = ConversationRepository().get_or_create(client, user_id, "document", source_id)
    messages, total = MessageRepository().list_by_conversation(client, conv.id)
    assert total == 2
    assert messages[0].role == "user"
    assert messages[0].content == "Where is the Eiffel Tower?"
    assert messages[1].role == "assistant"
    assert messages[1].content == full_reply
    assert messages[1].status == "ok"


def test_send_message_with_persona_uses_persona_system_prompt():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    source_id = _seed_source_with_chunk(client, user_id, "Photosynthesis converts light into chemical energy.")

    list(ChatService().send_message(client, user_id, "document", source_id, "Explain this simply.", persona_id="lucas"))

    conv = ConversationRepository().get_or_create(client, user_id, "document", source_id)
    messages, _ = MessageRepository().list_by_conversation(client, conv.id)
    assistant_message = messages[1]
    assert assistant_message.persona_id == "lucas"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/app/chat/test_service.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.chat.service'`

- [ ] **Step 3: Write the personas and service**

```python
# backend/app/chat/persona.py
from dataclasses import dataclass


@dataclass
class Persona:
    id: str
    name: str
    level: str
    system_prompt: str


PERSONAS: dict[str, Persona] = {
    "pranav": Persona(
        id="pranav", name="Pranav", level="expert",
        system_prompt="You are Pranav, an expert-level tutor. Give precise, technically rigorous answers.",
    ),
    "lucas": Persona(
        id="lucas", name="Lucas", level="beginner",
        system_prompt="You are Lucas, a beginner-friendly tutor. Explain things simply, avoid jargon, use analogies.",
    ),
    "marcus": Persona(
        id="marcus", name="Marcus", level="advanced",
        system_prompt="You are Marcus, an advanced tutor. Assume strong prior knowledge, focus on nuance and edge cases.",
    ),
}
```

```python
# backend/app/chat/service.py
from typing import Iterator, Optional

from app.chat.persona import PERSONAS
from app.chat.repository import ConversationRepository, MessageRepository
from app.chat.schema import MessageSchema
from app.llm.base import ChatMessage, LLMError
from app.llm.registry import get_provider
from app.retrieval.service import RetrievalService
from core.utils.id import generate_id

HISTORY_LIMIT = 10


class ChatService:
    def __init__(self) -> None:
        self._conversations = ConversationRepository()
        self._messages = MessageRepository()
        self._retrieval = RetrievalService()

    def send_message(
        self,
        client,
        user_id: str,
        source_type: str,
        source_id: str,
        content: str,
        persona_id: Optional[str] = None,
        page_number: Optional[int] = None,
        page_window: Optional[int] = None,
        provider_name: str = "ollama",
    ) -> Iterator[str]:
        conversation = self._conversations.get_or_create(client, user_id, source_type, source_id)
        self._messages.insert(
            client, MessageSchema(id=generate_id(), conversation_id=conversation.id, role="user", content=content)
        )

        hits = self._retrieval.hybrid_search(
            client, source_type, source_id, content, page_number=page_number, page_window=page_window,
        )
        context_text = "\n\n".join(h.text for h in hits)
        citations = [{"chunk_id": h.chunk_id, "page_number": h.page_number, "timestamp_seconds": h.timestamp_seconds}
                     for h in hits]

        # list_by_conversation returns the OLDEST page first (ORDER BY created_at ASC) —
        # fetch everything and slice the last HISTORY_LIMIT so the just-inserted current
        # message is never dropped once a conversation exceeds HISTORY_LIMIT messages.
        history_items, _ = self._messages.list_by_conversation(client, conversation.id, page=1, page_size=10_000)
        history = [ChatMessage(role=m.role, content=m.content) for m in history_items[-HISTORY_LIMIT:]]

        persona = PERSONAS.get(persona_id) if persona_id else None
        system_prompt = persona.system_prompt if persona else "You are a helpful tutor answering questions about the provided material."
        messages = [
            ChatMessage(role="system", content=f"{system_prompt}\n\nRelevant context:\n{context_text}"),
            *history,
        ]

        provider = get_provider(provider_name)
        accumulated = []
        try:
            for text_chunk in provider.stream(messages):
                accumulated.append(text_chunk)
                yield text_chunk
            self._messages.insert(
                client, MessageSchema(id=generate_id(), conversation_id=conversation.id, role="assistant",
                                       persona_id=persona_id, content="".join(accumulated), citations=citations,
                                       status="ok")
            )
        except LLMError:
            self._messages.insert(
                client, MessageSchema(id=generate_id(), conversation_id=conversation.id, role="assistant",
                                       persona_id=persona_id, content="".join(accumulated), citations=citations,
                                       status="failed")
            )
            raise
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/app/chat/test_service.py -v`
Expected: 2 passed. Requires real local Ollama (HyDE inside `hybrid_search` + the chat completion itself).

- [ ] **Step 5: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add backend/app/chat/persona.py backend/app/chat/service.py backend/tests/app/chat/test_service.py
git commit -m "feat(backend): add ChatService (streaming query flow, personas, citations)"
```

---

### Task 6: Dual-learner mode

**Files:**
- Modify: `backend/app/chat/service.py`
- Test: `backend/tests/app/chat/test_dual_learner.py`

**Interfaces:**
- Consumes: everything Task 5 built.
- Produces: `ChatService.dual_learner_turn(client, user_id, source_type, source_id, user_message=None, persona_a="lucas", persona_b="marcus", page_number=None, page_window=None, provider_name="ollama") -> Iterator[tuple[str, str]]` — a generator yielding `(persona_id, text_chunk)` tuples: builds shared retrieval/history context once, streams persona A's full turn (each chunk tagged `("lucas", chunk)`), persists A's message, then streams persona B's turn — which includes A's just-persisted message in its own history context — tagged `("marcus", chunk)`, persists B's message. If `user_message` is provided, it's persisted as a `role="user"` message before both persona turns (this is how a user "joins" the conversation between turns, per the design's dual-learner description). Task 7's dual-learner SSE route consumes this exact generator shape.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/app/chat/test_dual_learner.py
import uuid

from app.chat.repository import ConversationRepository, MessageRepository
from app.chat.service import ChatService
from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.vectorstore.store import VectorStore
from core.db import get_db_client
from migrations.apply import apply_all


def _seed_source_with_chunk(client, text: str) -> str:
    source_id = uuid.uuid4().hex[:32]
    chunk = ChunkSchema(id=uuid.uuid4().hex[:32], source_type="document", source_id=source_id, position=0,
                          page_number=1, text=text)
    ChunkRepository().insert_many(client, [chunk])
    VectorStore(source_id=f"document_{source_id}").add(ids=[chunk.id], documents=[text], metadatas=[{"page_number": 1}])
    return source_id


def test_dual_learner_turn_streams_both_personas_and_persists_both_messages():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    source_id = _seed_source_with_chunk(client, "The mitochondria is the powerhouse of the cell.")

    events = list(ChatService().dual_learner_turn(client, user_id, "document", source_id, user_message="What is a mitochondria?"))

    personas_seen = {persona for persona, _ in events}
    assert personas_seen == {"lucas", "marcus"}

    conv = ConversationRepository().get_or_create(client, user_id, "document", source_id)
    messages, total = MessageRepository().list_by_conversation(client, conv.id, page=1, page_size=10)
    roles_and_personas = [(m.role, m.persona_id) for m in messages]
    assert ("user", None) in roles_and_personas
    assert ("assistant", "lucas") in roles_and_personas
    assert ("assistant", "marcus") in roles_and_personas
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/app/chat/test_dual_learner.py -v`
Expected: FAIL — `AttributeError: 'ChatService' object has no attribute 'dual_learner_turn'`

- [ ] **Step 3: Add `dual_learner_turn` to `ChatService`**

```python
# backend/app/chat/service.py — add this method to the existing ChatService class, and add this helper method too
    def _build_context_and_history(self, client, source_type, source_id, query, page_number, page_window):
        hits = self._retrieval.hybrid_search(
            client, source_type, source_id, query, page_number=page_number, page_window=page_window,
        )
        context_text = "\n\n".join(h.text for h in hits)
        citations = [{"chunk_id": h.chunk_id, "page_number": h.page_number, "timestamp_seconds": h.timestamp_seconds}
                     for h in hits]
        return context_text, citations

    def dual_learner_turn(
        self,
        client,
        user_id: str,
        source_type: str,
        source_id: str,
        user_message: Optional[str] = None,
        persona_a: str = "lucas",
        persona_b: str = "marcus",
        page_number: Optional[int] = None,
        page_window: Optional[int] = None,
        provider_name: str = "ollama",
    ) -> Iterator[tuple[str, str]]:
        conversation = self._conversations.get_or_create(client, user_id, source_type, source_id)

        if user_message:
            self._messages.insert(
                client, MessageSchema(id=generate_id(), conversation_id=conversation.id, role="user", content=user_message)
            )

        query_text = user_message or "Continue the discussion."
        context_text, citations = self._build_context_and_history(client, source_type, source_id, query_text, page_number, page_window)
        provider = get_provider(provider_name)

        for persona_id in (persona_a, persona_b):
            persona = PERSONAS[persona_id]
            # Same fix as send_message: list_by_conversation returns oldest-first, so
            # fetch everything and slice the most recent HISTORY_LIMIT in Python.
            history_items, _ = self._messages.list_by_conversation(client, conversation.id, page=1, page_size=10_000)
            history = [ChatMessage(role=m.role, content=m.content) for m in history_items[-HISTORY_LIMIT:]]
            messages = [
                ChatMessage(role="system", content=f"{persona.system_prompt}\n\nRelevant context:\n{context_text}"),
                *history,
            ]
            accumulated = []
            try:
                for text_chunk in provider.stream(messages):
                    accumulated.append(text_chunk)
                    yield persona_id, text_chunk
                self._messages.insert(
                    client, MessageSchema(id=generate_id(), conversation_id=conversation.id, role="assistant",
                                           persona_id=persona_id, content="".join(accumulated), citations=citations,
                                           status="ok")
                )
            except LLMError:
                self._messages.insert(
                    client, MessageSchema(id=generate_id(), conversation_id=conversation.id, role="assistant",
                                           persona_id=persona_id, content="".join(accumulated), citations=citations,
                                           status="failed")
                )
                raise
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/app/chat/test_dual_learner.py -v`
Expected: 1 passed. Requires real local Ollama (2 full generations).

- [ ] **Step 5: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add backend/app/chat/service.py backend/tests/app/chat/test_dual_learner.py
git commit -m "feat(backend): add dual-learner turn orchestration to ChatService"
```

---

### Task 7: `api/v1/chat` routes (SSE)

**Files:**
- Create: `backend/api/v1/chat/__init__.py` (empty), `request.py`, `response.py`, `routes.py`
- Modify: `backend/api/v1/router.py`
- Test: `backend/tests/api/chat/__init__.py` (empty), `test_routes.py`

**Interfaces:**
- Consumes: `ChatService.send_message`/`dual_learner_turn` (Tasks 5-6), `ConversationRepository`/`MessageRepository` (Task 4), `get_current_user_id` (Phase 1).
- Produces: `POST /api/v1/chat/{source_type}/{source_id}/messages` (SSE stream of the assistant's reply), `POST /api/v1/chat/{source_type}/{source_id}/dual-learner` (SSE stream tagged by persona), `GET /api/v1/chat/conversations` (list, `ApiResponse[list[ConversationResponse]]`), `GET /api/v1/chat/conversations/{conversation_id}/messages` (paginated history, `ApiResponse[MessageListResponse]`).

- [ ] **Step 1: Write the failing test**

SSE responses are tested via `TestClient`'s streaming support (`client.stream(...)`, a standard `httpx`-based context manager FastAPI's `TestClient` inherits).

```python
# backend/tests/api/chat/test_routes.py
import json
import uuid

from fastapi.testclient import TestClient

from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.vectorstore.store import VectorStore
from core.db import get_db_client
from core.security.jwt import create_access_token
from app.auth.repository import UserRepository
from app.auth.schema import UserSchema
from main import app
from migrations.apply import apply_all

client = TestClient(app)


def _auth_header() -> dict:
    apply_all()
    db = get_db_client()
    user = UserRepository().insert(
        db, UserSchema(id=uuid.uuid4().hex[:32], email=f"chat-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    )
    token = create_access_token({"sub": user.id, "email": user.email})
    return {"Authorization": f"Bearer {token}"}


def _seed_source() -> str:
    db = get_db_client()
    source_id = uuid.uuid4().hex[:32]
    chunk = ChunkSchema(id=uuid.uuid4().hex[:32], source_type="document", source_id=source_id, position=0,
                          page_number=1, text="The capital of France is Paris.")
    ChunkRepository().insert_many(db, [chunk])
    VectorStore(source_id=f"document_{source_id}").add(ids=[chunk.id], documents=[chunk.text], metadatas=[{"page_number": 1}])
    return source_id


def test_send_message_streams_sse_and_appears_in_history():
    headers = _auth_header()
    source_id = _seed_source()

    with client.stream("POST", f"/api/v1/chat/document/{source_id}/messages", headers=headers,
                        json={"content": "What is the capital of France?"}) as response:
        assert response.status_code == 200
        body = "".join(response.iter_text())
    assert len(body) > 0

    conversations = client.get("/api/v1/chat/conversations", headers=headers).json()["data"]
    assert len(conversations) == 1
    conv_id = conversations[0]["id"]

    history = client.get(f"/api/v1/chat/conversations/{conv_id}/messages", headers=headers).json()["data"]
    assert history["total"] == 2
    assert history["items"][0]["role"] == "user"
    assert history["items"][1]["role"] == "assistant"


def test_cannot_view_another_users_conversation_messages():
    headers_a = _auth_header()
    headers_b = _auth_header()
    source_id = _seed_source()
    with client.stream("POST", f"/api/v1/chat/document/{source_id}/messages", headers=headers_a,
                        json={"content": "hello"}) as response:
        list(response.iter_text())

    conv_id = client.get("/api/v1/chat/conversations", headers=headers_a).json()["data"][0]["id"]

    response = client.get(f"/api/v1/chat/conversations/{conv_id}/messages", headers=headers_b)

    assert response.status_code == 404


def _authed_user() -> tuple[dict, str]:
    """Like _auth_header(), but also returns the created user's id directly
    (needed to seed a document owned by a SPECIFIC user for ownership tests)."""
    apply_all()
    db = get_db_client()
    user = UserRepository().insert(
        db, UserSchema(id=uuid.uuid4().hex[:32], email=f"chat-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    )
    token = create_access_token({"sub": user.id, "email": user.email})
    return {"Authorization": f"Bearer {token}"}, user.id


def test_cannot_send_message_against_another_users_document():
    # Direct regression test for the exact bug class Plan 2a's final review found
    # repeatedly: an authenticated route with a source id in the URL that never
    # checks the source belongs to the caller. User B must not be able to chat
    # against (and thereby read retrieved content from) user A's document.
    from app.documents.repository import DocumentRepository
    from app.documents.schema import DocumentSchema

    headers_a, user_a_id = _authed_user()
    headers_b, _ = _authed_user()
    db = get_db_client()
    source_id = uuid.uuid4().hex[:32]
    DocumentRepository().insert(
        db, DocumentSchema(id=source_id, user_id=user_a_id, title="doc", filename="f.pdf", status="ready", page_count=1)
    )

    response = client.post(f"/api/v1/chat/document/{source_id}/messages", headers=headers_b,
                            json={"content": "hello"})

    assert response.status_code == 404
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/api/chat/test_routes.py -v`
Expected: FAIL — 404, routes don't exist yet.

- [ ] **Step 3: Write the request/response schemas and routes**

```python
# backend/api/v1/chat/request.py
from typing import Optional

from pydantic import BaseModel, Field


class SendMessageRequest(BaseModel):
    content: str = Field(min_length=1)
    persona_id: Optional[str] = None
    page_number: Optional[int] = None
    page_window: Optional[int] = None

    model_config = {"from_attributes": True}


class DualLearnerRequest(BaseModel):
    user_message: Optional[str] = None
    page_number: Optional[int] = None
    page_window: Optional[int] = None

    model_config = {"from_attributes": True}
```

```python
# backend/api/v1/chat/response.py
from typing import Optional

from pydantic import BaseModel


class ConversationResponse(BaseModel):
    id: str
    source_type: str
    source_id: str

    model_config = {"from_attributes": True}


class MessageResponse(BaseModel):
    id: str
    role: str
    persona_id: Optional[str] = None
    content: str
    citations: list
    status: str

    model_config = {"from_attributes": True}


class MessageListResponse(BaseModel):
    items: list[MessageResponse]
    total: int
    page: int
    page_size: int

    model_config = {"from_attributes": True}
```

```python
# backend/api/v1/chat/routes.py
import json
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from api.v1.chat.request import DualLearnerRequest, SendMessageRequest
from api.v1.chat.response import ConversationResponse, MessageListResponse, MessageResponse
from app.chat.repository import ConversationRepository, MessageRepository
from app.chat.service import ChatService
from app.documents.repository import DocumentRepository
from app.retrieval.enum import SourceType
from app.youtube.repository import VideoRepository
from core.db import get_db_client
from core.security import get_current_user_id
from core.utils.api_status_mapping import ApiResponse, not_found, ok

router = APIRouter(tags=["Chat"])
_service = ChatService()
_conversations = ConversationRepository()
_messages = MessageRepository()
_documents = DocumentRepository()
_videos = VideoRepository()
DBClient = Annotated[object, Depends(get_db_client)]
CurrentUserId = Annotated[str, Depends(get_current_user_id)]


def _assert_owns_source(client, user_id: str, source_type: SourceType, source_id: str) -> None:
    # Same pattern as api/v1/retrieval/routes.py's _assert_owns_source — required
    # because Plan 2a's final review found this exact bug class (an authenticated
    # route that never checks source ownership) four separate times. ChatService
    # itself deliberately does NOT do this check; this route is its caller and
    # owns it instead.
    if source_type == SourceType.DOCUMENT:
        doc = _documents.get_by_id(client, source_id)
        if doc is None or doc.user_id != user_id:
            raise not_found("Source not found.")
    elif source_type == SourceType.VIDEO:
        video = _videos.get_by_id(client, source_id)
        if video is None or video.user_id != user_id:
            raise not_found("Source not found.")
    else:
        raise not_found("Source not found.")


@router.post(
    "/{source_type}/{source_id}/messages",
    summary="Send a chat message (SSE)",
    description="Streams the assistant's reply as it generates, always using HyDE-assisted retrieval plus conversation history.",
)
def send_message(source_type: SourceType, source_id: str, payload: SendMessageRequest, client: DBClient, user_id: CurrentUserId):
    _assert_owns_source(client, user_id, source_type, source_id)

    def event_stream():
        for chunk in _service.send_message(
            client, user_id, source_type.value, source_id, payload.content,
            persona_id=payload.persona_id, page_number=payload.page_number, page_window=payload.page_window,
        ):
            yield chunk
    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post(
    "/{source_type}/{source_id}/dual-learner",
    summary="Run a dual-learner turn (SSE)",
    description="Streams both personas' replies in sequence, each chunk tagged with which persona is speaking.",
)
def dual_learner(source_type: SourceType, source_id: str, payload: DualLearnerRequest, client: DBClient, user_id: CurrentUserId):
    _assert_owns_source(client, user_id, source_type, source_id)

    def event_stream():
        for persona_id, text_chunk in _service.dual_learner_turn(
            client, user_id, source_type.value, source_id, user_message=payload.user_message,
            page_number=payload.page_number, page_window=payload.page_window,
        ):
            yield f"data: {json.dumps({'persona': persona_id, 'delta': text_chunk})}\n\n"
    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get(
    "/conversations",
    response_model=ApiResponse[list[ConversationResponse]],
    summary="List my conversations",
    description="Returns all conversations owned by the current user.",
)
def list_conversations(client: DBClient, user_id: CurrentUserId):
    conversations = _conversations.list_by_user(client, user_id)
    return ok([ConversationResponse(id=c.id, source_type=c.source_type, source_id=c.source_id) for c in conversations],
              message="Conversations retrieved.")


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=ApiResponse[MessageListResponse],
    summary="Get a conversation's message history",
    description="Returns paginated message history for a conversation owned by the current user.",
)
def get_messages(conversation_id: str, client: DBClient, user_id: CurrentUserId, page: int = 1, page_size: int = 50):
    conversation = _conversations.get_by_id(client, conversation_id)
    if conversation is None or conversation.user_id != user_id:
        raise not_found("Conversation not found.")
    items, total = _messages.list_by_conversation(client, conversation_id, page=page, page_size=page_size)
    response = MessageListResponse(
        items=[MessageResponse(id=m.id, role=m.role, persona_id=m.persona_id, content=m.content,
                                citations=m.citations, status=m.status) for m in items],
        total=total, page=page, page_size=page_size,
    )
    return ok(response, message="Messages retrieved.")
```

Modify `backend/api/v1/router.py` — read current content first, then add the chat router:
```python
from fastapi import APIRouter

from api.v1.auth.routes import router as auth_router
from api.v1.chat.routes import router as chat_router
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
api_router.include_router(chat_router, prefix="/chat")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/api/chat/test_routes.py -v`
Expected: 3 passed. Requires real local Ollama.

- [ ] **Step 5: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add backend/api/v1/chat backend/api/v1/router.py backend/tests/api/chat
git commit -m "feat(backend): add chat routes (SSE send-message, dual-learner, conversation history)"
```

---

### Task 8: Markdown export

**Files:**
- Modify: `backend/api/v1/chat/routes.py`
- Test: `backend/tests/api/chat/test_export.py`

**Interfaces:**
- Consumes: `ConversationRepository`/`MessageRepository` (Task 4).
- Produces: `GET /api/v1/chat/conversations/{conversation_id}/export` — returns raw `text/markdown`, not the `ApiResponse` envelope (this is a download, not a JSON API response).

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/api/chat/test_export.py
import uuid

from fastapi.testclient import TestClient

from app.auth.repository import UserRepository
from app.auth.schema import UserSchema
from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.vectorstore.store import VectorStore
from core.db import get_db_client
from core.security.jwt import create_access_token
from main import app
from migrations.apply import apply_all

client = TestClient(app)


def _auth_header() -> dict:
    apply_all()
    db = get_db_client()
    user = UserRepository().insert(
        db, UserSchema(id=uuid.uuid4().hex[:32], email=f"export-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    )
    token = create_access_token({"sub": user.id, "email": user.email})
    return {"Authorization": f"Bearer {token}"}


def test_export_returns_markdown_with_conversation_content():
    headers = _auth_header()
    db = get_db_client()
    source_id = uuid.uuid4().hex[:32]
    chunk = ChunkSchema(id=uuid.uuid4().hex[:32], source_type="document", source_id=source_id, position=0,
                          page_number=1, text="Water boils at 100 degrees Celsius at sea level.")
    ChunkRepository().insert_many(db, [chunk])
    VectorStore(source_id=f"document_{source_id}").add(ids=[chunk.id], documents=[chunk.text], metadatas=[{"page_number": 1}])

    with client.stream("POST", f"/api/v1/chat/document/{source_id}/messages", headers=headers,
                        json={"content": "At what temperature does water boil?"}) as response:
        list(response.iter_text())

    conv_id = client.get("/api/v1/chat/conversations", headers=headers).json()["data"][0]["id"]

    response = client.get(f"/api/v1/chat/conversations/{conv_id}/export", headers=headers)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/markdown")
    assert "At what temperature does water boil?" in response.text
    assert "**User:**" in response.text


def test_cannot_export_another_users_conversation():
    headers_a = _auth_header()
    headers_b = _auth_header()
    db = get_db_client()
    source_id = uuid.uuid4().hex[:32]
    chunk = ChunkSchema(id=uuid.uuid4().hex[:32], source_type="document", source_id=source_id, position=0,
                          page_number=1, text="Some content.")
    ChunkRepository().insert_many(db, [chunk])
    VectorStore(source_id=f"document_{source_id}").add(ids=[chunk.id], documents=[chunk.text], metadatas=[{"page_number": 1}])
    with client.stream("POST", f"/api/v1/chat/document/{source_id}/messages", headers=headers_a,
                        json={"content": "hi"}) as response:
        list(response.iter_text())
    conv_id = client.get("/api/v1/chat/conversations", headers=headers_a).json()["data"][0]["id"]

    response = client.get(f"/api/v1/chat/conversations/{conv_id}/export", headers=headers_b)

    assert response.status_code == 404
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/api/chat/test_export.py -v`
Expected: FAIL — 404, route doesn't exist yet.

- [ ] **Step 3: Add the export route**

```python
# backend/api/v1/chat/routes.py — add this import and route to the existing file
from fastapi import Response

...

@router.get(
    "/conversations/{conversation_id}/export",
    summary="Export a conversation as Markdown",
    description="Returns the full conversation history as a downloadable Markdown document.",
)
def export_conversation(conversation_id: str, client: DBClient, user_id: CurrentUserId):
    conversation = _conversations.get_by_id(client, conversation_id)
    if conversation is None or conversation.user_id != user_id:
        raise not_found("Conversation not found.")

    items, _ = _messages.list_by_conversation(client, conversation_id, page=1, page_size=10_000)
    lines = [f"# Conversation — {conversation.source_type} {conversation.source_id}\n"]
    for m in items:
        speaker = f"**{m.persona_id.title()}:**" if m.persona_id else ("**User:**" if m.role == "user" else "**Assistant:**")
        lines.append(f"{speaker}\n\n{m.content}\n")
    markdown = "\n".join(lines)
    return Response(content=markdown, media_type="text/markdown")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/api/chat/test_export.py -v`
Expected: 2 passed.

- [ ] **Step 5: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add backend/api/v1/chat/routes.py backend/tests/api/chat/test_export.py
git commit -m "feat(backend): add Markdown export for conversations"
```

---

### Task 9: `app/notes` module + routes

**Files:**
- Create: `backend/migrations/0008_create_notes.sql`
- Create: `backend/app/notes/__init__.py` (empty), `constant.py`, `schema.py`, `repository.py`
- Create: `backend/api/v1/notes/__init__.py` (empty), `request.py`, `response.py`, `routes.py`
- Modify: `backend/api/v1/router.py`
- Test: `backend/tests/app/notes/__init__.py` (empty), `test_repository.py`, `backend/tests/api/notes/__init__.py` (empty), `test_routes.py`

**Interfaces:**
- Consumes: `get_current_user_id` (Phase 1), `core.utils.id.generate_id`.
- Produces: `NoteSchema`; `NoteRepository.get_or_create(client, user_id, source_type, source_id) -> NoteSchema`, `.update_content(client, id, content) -> NoteSchema`; `GET /api/v1/notes/{source_type}/{source_id}` (get-or-create, returns current content), `PUT /api/v1/notes/{source_type}/{source_id}` (update content — this is the TipTap autosave endpoint; content is stored as opaque text, TipTap's own JSON-or-HTML serialization is a frontend concern, the backend just persists whatever string the client sends).

- [ ] **Step 1: Write the migration**

```sql
-- backend/migrations/0008_create_notes.sql
CREATE TABLE IF NOT EXISTS public.notes (
    id VARCHAR(32) PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL,
    source_type VARCHAR(16) NOT NULL,
    source_id VARCHAR(32) NOT NULL,
    content TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, source_type, source_id)
);
```

Run: `python -m migrations.apply` from `backend/`.

Extend `backend/conftest.py`'s truncate fixture's `tables` list to include `"public.notes"`.

- [ ] **Step 2: Write the failing repository test**

```python
# backend/tests/app/notes/test_repository.py
import uuid

from app.notes.repository import NoteRepository
from core.db import get_db_client
from migrations.apply import apply_all


def test_get_or_create_returns_empty_content_first_time():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    source_id = uuid.uuid4().hex[:32]

    note = NoteRepository().get_or_create(client, user_id, "document", source_id)

    assert note.content == ""


def test_get_or_create_is_idempotent():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    source_id = uuid.uuid4().hex[:32]

    first = NoteRepository().get_or_create(client, user_id, "document", source_id)
    second = NoteRepository().get_or_create(client, user_id, "document", source_id)

    assert first.id == second.id


def test_update_content_persists():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    source_id = uuid.uuid4().hex[:32]
    note = NoteRepository().get_or_create(client, user_id, "document", source_id)

    NoteRepository().update_content(client, note.id, "My study notes here.")

    fetched = NoteRepository().get_or_create(client, user_id, "document", source_id)
    assert fetched.content == "My study notes here."
```

- [ ] **Step 3: Run test to verify it fails**

Run: `pytest tests/app/notes/test_repository.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.notes.repository'`

- [ ] **Step 4: Write the schema and repository**

```python
# backend/app/notes/constant.py
SCHEMA_NAME = "public"
NOTES_TABLE = f"{SCHEMA_NAME}.notes"
```

```python
# backend/app/notes/schema.py
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class NoteSchema:
    id: str
    user_id: str
    source_type: str
    source_id: str
    content: str
    updated_at: Optional[datetime] = None
```

```python
# backend/app/notes/repository.py
from app.notes.constant import NOTES_TABLE
from app.notes.schema import NoteSchema
from core.utils.id import generate_id


def _dict_to_note(r: dict) -> NoteSchema:
    return NoteSchema(id=r["id"], user_id=r["user_id"], source_type=r["source_type"], source_id=r["source_id"],
                       content=r["content"], updated_at=r.get("updated_at"))


class NoteRepository:
    def get_or_create(self, client, user_id: str, source_type: str, source_id: str) -> NoteSchema:
        cols, rows = client.fetch(
            f"SELECT * FROM {NOTES_TABLE} WHERE user_id=%s AND source_type=%s AND source_id=%s",
            [user_id, source_type, source_id],
        )
        if rows:
            return _dict_to_note(dict(zip(cols, rows[0])))

        note_id = generate_id()
        client.execute(
            f"INSERT INTO {NOTES_TABLE} (id, user_id, source_type, source_id, content) VALUES (%s, %s, %s, %s, '') "
            f"ON CONFLICT (user_id, source_type, source_id) DO NOTHING",
            [note_id, user_id, source_type, source_id],
        )
        return self.get_or_create(client, user_id, source_type, source_id)

    def get_by_id(self, client, id: str):
        cols, rows = client.fetch(f"SELECT * FROM {NOTES_TABLE} WHERE id=%s", [id])
        if not rows:
            return None
        return _dict_to_note(dict(zip(cols, rows[0])))

    def update_content(self, client, id: str, content: str) -> NoteSchema:
        client.execute(f"UPDATE {NOTES_TABLE} SET content=%s, updated_at=now() WHERE id=%s", [content, id])
        return self.get_by_id(client, id)
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/app/notes/test_repository.py -v`
Expected: 3 passed.

- [ ] **Step 6: Write the failing route test**

```python
# backend/tests/api/notes/test_routes.py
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
        db, UserSchema(id=uuid.uuid4().hex[:32], email=f"notes-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    )
    token = create_access_token({"sub": user.id, "email": user.email})
    return {"Authorization": f"Bearer {token}"}


def test_get_creates_empty_note_then_update_persists():
    headers = _auth_header()
    source_id = uuid.uuid4().hex[:32]

    first = client.get(f"/api/v1/notes/document/{source_id}", headers=headers)
    assert first.status_code == 200
    assert first.json()["data"]["content"] == ""

    update = client.put(f"/api/v1/notes/document/{source_id}", headers=headers, json={"content": "notes go here"})
    assert update.status_code == 200

    second = client.get(f"/api/v1/notes/document/{source_id}", headers=headers)
    assert second.json()["data"]["content"] == "notes go here"


def test_notes_are_isolated_per_user():
    headers_a = _auth_header()
    headers_b = _auth_header()
    source_id = uuid.uuid4().hex[:32]

    client.put(f"/api/v1/notes/document/{source_id}", headers=headers_a, json={"content": "A's private notes"})

    b_note = client.get(f"/api/v1/notes/document/{source_id}", headers=headers_b)

    assert b_note.json()["data"]["content"] == ""
```

- [ ] **Step 7: Run test to verify it fails**

Run: `pytest tests/api/notes/test_routes.py -v`
Expected: FAIL — 404, routes don't exist yet.

- [ ] **Step 8: Write the request/response schemas and routes**

```python
# backend/api/v1/notes/request.py
from pydantic import BaseModel


class UpdateNoteRequest(BaseModel):
    content: str

    model_config = {"from_attributes": True}
```

```python
# backend/api/v1/notes/response.py
from pydantic import BaseModel


class NoteResponse(BaseModel):
    source_type: str
    source_id: str
    content: str

    model_config = {"from_attributes": True}
```

```python
# backend/api/v1/notes/routes.py
from typing import Annotated

from fastapi import APIRouter, Depends

from api.v1.notes.request import UpdateNoteRequest
from api.v1.notes.response import NoteResponse
from app.notes.repository import NoteRepository
from core.db import get_db_client
from core.security import get_current_user_id
from core.utils.api_status_mapping import ApiResponse, ok

router = APIRouter(tags=["Notes"])
_notes = NoteRepository()
DBClient = Annotated[object, Depends(get_db_client)]
CurrentUserId = Annotated[str, Depends(get_current_user_id)]


@router.get(
    "/{source_type}/{source_id}",
    response_model=ApiResponse[NoteResponse],
    summary="Get (or create) my note for a source",
    description="Returns the current user's note content for a source, creating an empty note on first access.",
)
def get_note(source_type: str, source_id: str, client: DBClient, user_id: CurrentUserId):
    note = _notes.get_or_create(client, user_id, source_type, source_id)
    return ok(NoteResponse(source_type=note.source_type, source_id=note.source_id, content=note.content),
              message="Note retrieved.")


@router.put(
    "/{source_type}/{source_id}",
    response_model=ApiResponse[NoteResponse],
    summary="Update my note for a source",
    description="Overwrites the current user's note content for a source (autosave endpoint).",
)
def update_note(source_type: str, source_id: str, payload: UpdateNoteRequest, client: DBClient, user_id: CurrentUserId):
    note = _notes.get_or_create(client, user_id, source_type, source_id)
    updated = _notes.update_content(client, note.id, payload.content)
    return ok(NoteResponse(source_type=updated.source_type, source_id=updated.source_id, content=updated.content),
              message="Note updated.")
```

(Ownership is implicit and correct here — `get_or_create`/`update_content` are always scoped by the authenticated `user_id` from the path's own lookup key, not a bare id passed in from elsewhere, so there's no id-guessing surface: a note is addressed by `(user_id, source_type, source_id)` where `user_id` always comes from the token, never from the request.)

Modify `backend/api/v1/router.py` — add the notes router:
```python
from fastapi import APIRouter

from api.v1.auth.routes import router as auth_router
from api.v1.chat.routes import router as chat_router
from api.v1.documents.routes import router as documents_router
from api.v1.health.routes import router as health_router
from api.v1.notes.routes import router as notes_router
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
api_router.include_router(chat_router, prefix="/chat")
api_router.include_router(notes_router, prefix="/notes")
```

- [ ] **Step 9: Run test to verify it passes**

Run: `pytest tests/api/notes/test_routes.py -v`
Expected: 2 passed.

- [ ] **Step 10: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: all pass.

- [ ] **Step 11: Commit**

```bash
git add backend/migrations/0008_create_notes.sql backend/app/notes backend/api/v1/notes backend/api/v1/router.py backend/conftest.py backend/tests/app/notes backend/tests/api/notes
git commit -m "feat(backend): add notes module (TipTap workspace persistence, one note per source)"
```

---

### Task 10: `app/search` (global cross-document search) + routes

**Files:**
- Create: `backend/app/search/__init__.py` (empty), `service.py`
- Create: `backend/api/v1/search/__init__.py` (empty), `request.py`, `response.py`, `routes.py`
- Modify: `backend/api/v1/router.py`
- Test: `backend/tests/app/search/__init__.py` (empty), `test_service.py`, `backend/tests/api/search/__init__.py` (empty), `test_routes.py`

**Interfaces:**
- Consumes: `RetrievalService.hybrid_search`/`RetrievalHit` (Plan 2a), `DocumentRepository.list_by_user` (Plan 2a), `VideoRepository.list_by_user` (Plan 2a).
- Produces: `SearchService.global_search(client, user_id, query, n_results=10) -> list[RetrievalHit]` — runs `hybrid_search` once per one of the user's sources (documents + videos) and concatenates results, capped at `n_results`. `POST /api/v1/search`.

Known scaling limitation, accepted for this plan: this re-runs HyDE generation once per source rather than sharing a single hypothetical-answer generation across all sources. For a user with a handful of documents/videos this is fine on local Ollama; at real scale (dozens+ of sources) this would need a shared-HyDE refactor. Documented here rather than fixed now, per YAGNI — this plan doesn't have evidence yet of how large a real user's source count gets.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/app/search/test_service.py
import uuid

from app.documents.repository import DocumentRepository
from app.documents.schema import DocumentSchema
from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.search.service import SearchService
from app.vectorstore.store import VectorStore
from core.db import get_db_client
from migrations.apply import apply_all


def test_global_search_finds_hits_across_multiple_documents():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]

    doc_a = DocumentRepository().insert(client, DocumentSchema(id=uuid.uuid4().hex[:32], user_id=user_id, title="A", filename="a.pdf"))
    doc_b = DocumentRepository().insert(client, DocumentSchema(id=uuid.uuid4().hex[:32], user_id=user_id, title="B", filename="b.pdf"))

    chunk_a = ChunkSchema(id=uuid.uuid4().hex[:32], source_type="document", source_id=doc_a.id, position=0,
                            page_number=1, text="The Great Wall of China is visible from space, a common myth.")
    chunk_b = ChunkSchema(id=uuid.uuid4().hex[:32], source_type="document", source_id=doc_b.id, position=0,
                            page_number=1, text="Photosynthesis occurs in the chloroplasts of plant cells.")
    ChunkRepository().insert_many(client, [chunk_a, chunk_b])
    VectorStore(source_id=f"document_{doc_a.id}").add(ids=[chunk_a.id], documents=[chunk_a.text], metadatas=[{"page_number": 1}])
    VectorStore(source_id=f"document_{doc_b.id}").add(ids=[chunk_b.id], documents=[chunk_b.text], metadatas=[{"page_number": 1}])

    hits = SearchService().global_search(client, user_id, "Great Wall of China")

    assert any(h.chunk_id == chunk_a.id for h in hits)


def test_global_search_excludes_other_users_sources():
    apply_all()
    client = get_db_client()
    user_a = uuid.uuid4().hex[:32]
    user_b = uuid.uuid4().hex[:32]

    doc_b = DocumentRepository().insert(client, DocumentSchema(id=uuid.uuid4().hex[:32], user_id=user_b, title="B", filename="b.pdf"))
    chunk_b = ChunkSchema(id=uuid.uuid4().hex[:32], source_type="document", source_id=doc_b.id, position=0,
                            page_number=1, text="This belongs to user B only.")
    ChunkRepository().insert_many(client, [chunk_b])
    VectorStore(source_id=f"document_{doc_b.id}").add(ids=[chunk_b.id], documents=[chunk_b.text], metadatas=[{"page_number": 1}])

    hits = SearchService().global_search(client, user_a, "belongs to user B")

    assert all(h.chunk_id != chunk_b.id for h in hits)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/app/search/test_service.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.search.service'`

- [ ] **Step 3: Write the service**

```python
# backend/app/search/service.py
from app.documents.repository import DocumentRepository
from app.retrieval.service import RetrievalHit, RetrievalService
from app.youtube.repository import VideoRepository


class SearchService:
    def __init__(self) -> None:
        self._retrieval = RetrievalService()
        self._documents = DocumentRepository()
        self._videos = VideoRepository()

    def global_search(self, client, user_id: str, query: str, n_results: int = 10) -> list[RetrievalHit]:
        sources = [("document", d.id) for d in self._documents.list_by_user(client, user_id)]
        sources += [("video", v.id) for v in self._videos.list_by_user(client, user_id)]

        all_hits: list[RetrievalHit] = []
        for source_type, source_id in sources:
            all_hits.extend(self._retrieval.hybrid_search(client, source_type, source_id, query, n_results=n_results))

        return all_hits[:n_results]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/app/search/test_service.py -v`
Expected: 2 passed. Requires real local Ollama (one HyDE call per source).

- [ ] **Step 5: Write the failing route test**

```python
# backend/tests/api/search/test_routes.py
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


def _make_pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    return doc.tobytes()


def _auth_header() -> dict:
    apply_all()
    db = get_db_client()
    user = UserRepository().insert(
        db, UserSchema(id=uuid.uuid4().hex[:32], email=f"search-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    )
    token = create_access_token({"sub": user.id, "email": user.email})
    return {"Authorization": f"Bearer {token}"}


def test_global_search_returns_hit_from_uploaded_document():
    headers = _auth_header()
    files = {"file": ("volcano.pdf", io.BytesIO(_make_pdf_bytes("A volcano is an opening in the Earth's crust.")), "application/pdf")}
    client.post("/api/v1/documents/upload", headers=headers, files=files)

    response = client.post("/api/v1/search", headers=headers, json={"query": "opening in the Earth's crust"})

    assert response.status_code == 200
    hits = response.json()["data"]["hits"]
    assert any("volcano" in h["text"].lower() for h in hits)
```

- [ ] **Step 6: Run test to verify it fails**

Run: `pytest tests/api/search/test_routes.py -v`
Expected: FAIL — 404, route doesn't exist yet.

- [ ] **Step 7: Write the request/response schemas and route**

```python
# backend/api/v1/search/request.py
from pydantic import BaseModel, Field


class GlobalSearchRequest(BaseModel):
    query: str = Field(min_length=1)
    n_results: int = Field(default=10, ge=1, le=50)

    model_config = {"from_attributes": True}
```

```python
# backend/api/v1/search/response.py
from typing import Optional

from pydantic import BaseModel


class GlobalSearchHitResponse(BaseModel):
    chunk_id: str
    text: str
    page_number: Optional[int] = None
    timestamp_seconds: Optional[float] = None

    model_config = {"from_attributes": True}


class GlobalSearchResponse(BaseModel):
    hits: list[GlobalSearchHitResponse]

    model_config = {"from_attributes": True}
```

```python
# backend/api/v1/search/routes.py
from typing import Annotated

from fastapi import APIRouter, Depends

from api.v1.search.request import GlobalSearchRequest
from api.v1.search.response import GlobalSearchHitResponse, GlobalSearchResponse
from app.search.service import SearchService
from core.db import get_db_client
from core.security import get_current_user_id
from core.utils.api_status_mapping import ApiResponse, ok

router = APIRouter(tags=["Search"])
_service = SearchService()
DBClient = Annotated[object, Depends(get_db_client)]
CurrentUserId = Annotated[str, Depends(get_current_user_id)]


@router.post(
    "",
    response_model=ApiResponse[GlobalSearchResponse],
    summary="Search across all my documents and videos",
    description="Runs hybrid search across every source the current user owns.",
)
def global_search(payload: GlobalSearchRequest, client: DBClient, user_id: CurrentUserId):
    hits = _service.global_search(client, user_id, payload.query, n_results=payload.n_results)
    response = GlobalSearchResponse(
        hits=[GlobalSearchHitResponse(chunk_id=h.chunk_id, text=h.text, page_number=h.page_number,
                                       timestamp_seconds=h.timestamp_seconds) for h in hits]
    )
    return ok(response, message="Search completed.")
```

Modify `backend/api/v1/router.py` — add the search router:
```python
from fastapi import APIRouter

from api.v1.auth.routes import router as auth_router
from api.v1.chat.routes import router as chat_router
from api.v1.documents.routes import router as documents_router
from api.v1.health.routes import router as health_router
from api.v1.notes.routes import router as notes_router
from api.v1.retrieval.routes import router as retrieval_router
from api.v1.search.routes import router as search_router
from api.v1.study.routes import router as study_router
from api.v1.youtube.routes import router as youtube_router

api_router = APIRouter()
api_router.include_router(health_router, prefix="/health")
api_router.include_router(auth_router, prefix="/auth")
api_router.include_router(retrieval_router, prefix="/retrieval")
api_router.include_router(documents_router, prefix="/documents")
api_router.include_router(youtube_router, prefix="/youtube")
api_router.include_router(study_router, prefix="/study")
api_router.include_router(chat_router, prefix="/chat")
api_router.include_router(notes_router, prefix="/notes")
api_router.include_router(search_router, prefix="/search")
```

(No separate ownership check is needed here beyond what `global_search` already does — it only ever calls `hybrid_search` on sources drawn from `list_by_user(user_id)`, so it structurally cannot reach another user's source, unlike Plan 2a's `/retrieval/search` which took an arbitrary `source_id` from the caller.)

- [ ] **Step 8: Run test to verify it passes**

Run: `pytest tests/api/search/test_routes.py -v`
Expected: 1 passed.

- [ ] **Step 9: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: all pass.

- [ ] **Step 10: Commit**

```bash
git add backend/app/search backend/api/v1/search backend/api/v1/router.py backend/tests/app/search backend/tests/api/search
git commit -m "feat(backend): add global cross-source search"
```

---

### Task 11: End-to-end verification

**Files:** none created — verification only.

- [ ] **Step 1: Run the full backend suite from a clean state**

```bash
cd backend
python -m migrations.apply
pytest -v
```
Expected: all green (cloud LLM provider tests skip unless keys are set). If a test fails due to the documented Ollama "thinking model" empty-completion flake, retry it in isolation to confirm before investigating further.

- [ ] **Step 2: Manually verify the full conversation flow against a live server**

```bash
uvicorn main:app --reload
```
In another shell — register, log in, upload a real PDF, send a chat message (SSE), check history, export, take a note, run global search:
```bash
curl -X POST http://localhost:8000/api/v1/auth/register -H "Content-Type: application/json" -d "{\"email\":\"phase2b-check@example.com\",\"password\":\"test-password\"}"
curl -X POST http://localhost:8000/api/v1/auth/login -H "Content-Type: application/json" -d "{\"email\":\"phase2b-check@example.com\",\"password\":\"test-password\"}"
# copy access_token into TOKEN below
curl -X POST http://localhost:8000/api/v1/documents/upload -H "Authorization: Bearer TOKEN" -F "file=@/path/to/a/real.pdf"
# copy the returned document id into DOC_ID below
curl -N -X POST http://localhost:8000/api/v1/chat/document/DOC_ID/messages -H "Authorization: Bearer TOKEN" -H "Content-Type: application/json" -d "{\"content\":\"<a real question about the PDF>\"}"
curl http://localhost:8000/api/v1/chat/conversations -H "Authorization: Bearer TOKEN"
# copy the conversation id into CONV_ID below
curl http://localhost:8000/api/v1/chat/conversations/CONV_ID/messages -H "Authorization: Bearer TOKEN"
curl http://localhost:8000/api/v1/chat/conversations/CONV_ID/export -H "Authorization: Bearer TOKEN"
curl -X PUT http://localhost:8000/api/v1/notes/document/DOC_ID -H "Authorization: Bearer TOKEN" -H "Content-Type: application/json" -d "{\"content\":\"my test note\"}"
curl -N -X POST http://localhost:8000/api/v1/chat/document/DOC_ID/dual-learner -H "Authorization: Bearer TOKEN" -H "Content-Type: application/json" -d "{\"user_message\":\"<a real question>\"}"
curl -X POST http://localhost:8000/api/v1/search -H "Authorization: Bearer TOKEN" -H "Content-Type: application/json" -d "{\"query\":\"<a real phrase from the PDF>\"}"
```
Expected: the chat message streams real tokens; history shows both messages; export returns Markdown containing the real question; the note round-trips; dual-learner streams two tagged personas' replies; global search returns the uploaded document's real content. Stop the server after.

- [ ] **Step 3: Confirm no outstanding changes**

```bash
git status
```
If clean, Phase 2b is done. If not, stage and commit whatever remains with a message describing it.

---

## Self-Review Notes

- **Spec coverage:** the design spec's `app/chat` (Tasks 5-8), `app/notes` (Task 9), `app/search` (Task 10) all map directly. Personas (hardcoded per spec decision) — Task 5. Dual-learner (turn-based scripted exchange per spec decision) — Task 6. "Always do both" retrieval+context, no classifier — Task 5's `send_message` always calls `hybrid_search` unconditionally, matching the spec explicitly.
- **Placeholder scan:** no TBD/TODO; every step has complete, runnable code.
- **Type/signature consistency:** `ChatService.send_message`/`dual_learner_turn` (Task 5-6) are called identically by Task 7's routes. `MessageRepository.list_by_conversation`'s `(items, total)` tuple return is used identically by Task 7's history route and Task 8's export route. `RetrievalHit` (Plan 2a's Task 3) is used identically by Task 10's `SearchService` and Task 7's citation-building code in `ChatService`.
- **Scope check:** no new ingestion sources, no persona customization UI/CRUD, no conversation branching/forking, no real-time collaborative notes — all explicitly out of scope per the design spec. Learned-forward from Plan 2a: every new route taking a resource id (`conversation_id`) has an explicit, stated ownership check; `app/notes` and `app/search` are structurally immune to the IDOR class by construction (notes are keyed by `(user_id, source_type, source_id)` with `user_id` always from the token; search only ever touches sources drawn from `list_by_user`).
- **Phantom-API check:** every LLM streaming call in Task 2 (`openai` `stream=True` + `chunk.choices[0].delta.content`, `anthropic` `messages.stream()` + `stream.text_stream`, `google-genai` `generate_content_stream()` + `chunk.text`, `ollama` `stream=True` + `chunk.message.content`) was verified against current library documentation via Context7 before being written into this plan. `httpx`/FastAPI `TestClient.stream()` for testing SSE endpoints is standard, stable `httpx` client behavior, not treated as a phantom-API risk area.
