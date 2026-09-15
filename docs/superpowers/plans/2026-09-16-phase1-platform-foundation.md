# Phase 1 — ShiruVox Platform Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the four cross-cutting subsystems every later phase depends on — an LLM provider abstraction (4 adapters, runtime-switchable), a Chroma vector store wrapper, a pluggable document-ingestion contract, and the first real 4-layer feature module (`app/auth`) with register/login/me. Phase 2 builds document/YouTube features on top of `app/llm`, `app/vectorstore`, and `app/ingestion` without changing their public interfaces; Phase 3 reuses `app/llm`/`app/vectorstore`/`app/auth` for the voice subsystem.

**Architecture:** `app/llm`, `app/vectorstore`, and `app/ingestion` are cross-cutting **service** modules, not DB-backed CRUD entities — they have no table, so they skip the `constant/enum/schema/mapping/repository` half of `module-architecture.md`'s layout (same reasoning Phase 0 used for `/health`: the 4-layer split exists to structure DB-backed feature modules, and forcing empty schema/repository files onto a stateless service module is scope creep, not compliance). `app/auth` **is** a DB-backed entity (a real `users` table) and gets the full layered treatment — layer-by-layer, module-architecture.md's rules, no shortcuts.

**Tech Stack:** `openai`, `anthropic`, `ollama` (Python client), `google-genai` (Gemini), `chromadb`, `bcrypt` — added to `backend/pyproject.toml`. Postgres (from Phase 0) for the `users` table via a lightweight SQL-file migration runner (no Alembic — one table doesn't justify the dependency; add it in Phase 2 if the schema grows enough to need real migration tooling).

**Spec:** `E:\Work\Product\ShiruVox\revamp_shiruvox.md` (Section 3, Phase 1) and `C:\Users\prana\Downloads\module-architecture.md` (canonical layer rules for `app/auth`).

## Global Constraints

- **Postgres naming correction:** `module-architecture.md`'s `constant.py` pattern (`f"{DB_NAME}.{SCHEMA_NAME}.{TABLE_NAME}"`) is Snowflake/BigQuery-style 3-part naming. Postgres has no such thing — a connection is already scoped to one database, so every table reference from here on is 2-part: `f"{SCHEMA_NAME}.{TABLE_NAME}"`. This applies to every module built from this task forward, not just `app/auth`.
- Repository layer never imports from `api.*`; service never touches the DB client directly (module-architecture.md invariants 1–2).
- No raw dicts crossing layer boundaries — always typed dataclasses (invariant 3).
- Sort-column whitelist enforced via `safe_sort_column()` (invariant 4) — applies to `app/auth` if/when it grows a list endpoint; not needed for register/login/me.
- Soft delete only, `deleted_at IS NULL` filter on reads (invariant 5) — `app/auth`'s `users` table has the column and reads filter on it; no delete endpoint exists yet (YAGNI — nothing in this phase's spec calls for account deletion, so no repository method for it either, per Lean and Purposeful Code. Add it in the phase that actually needs it).
- All DB writes wrapped in try/except with rollback (invariant 6) — `core.db.postgres.client.DBClient.execute()` already does this (Phase 0); `app/auth/repository.py` uses `execute()` for the INSERT (not `fetch()`+`RETURNING`) specifically so this guarantee holds, then a separate read fetches the inserted row.
- Every API response uses `ApiResponse[T]` (invariant 7).
- Local-first: Ollama (already installed, models `qwen3.5:4b` and `nomic-embed-text` already pulled on this machine) is the provider that MUST live-verify with no API key. Cloud providers (OpenAI/Anthropic/Gemini) get real adapters but their live-call tests are `pytest.mark.skipif` on their API key being unset in `.env` — Phase 1 is complete without cloud keys; add a key later and the skipped test starts running with zero code changes.
- Vector embeddings use Ollama's `nomic-embed-text` model (already pulled) — no OpenAI embedding key needed, keeps the embedding-model policy fixed and local per the spec's "don't let embedding model vary" principle from `chat_with_youtube`.
- Lean code only — no password reset, no email verification, no refresh tokens, no admin roles. Register/login/me only.

---

## File Structure

```
backend/
├── app/
│   ├── llm/
│   │   ├── __init__.py
│   │   ├── base.py              # ChatMessage, CompletionResult, LLMProvider ABC
│   │   ├── openai_provider.py
│   │   ├── anthropic_provider.py
│   │   ├── gemini_provider.py
│   │   ├── ollama_provider.py
│   │   └── registry.py          # get_provider(name) -> LLMProvider
│   ├── vectorstore/
│   │   ├── __init__.py
│   │   ├── embedding.py         # OllamaEmbeddingFunction (Chroma EmbeddingFunction)
│   │   └── store.py             # get_chroma_client(), VectorStore
│   ├── ingestion/
│   │   ├── __init__.py
│   │   ├── base.py              # Chunk, IngestionSource ABC
│   │   └── simple_text.py       # SimpleTextSource (test/dev only; Phase 2 adds pdf.py/youtube.py)
│   └── auth/
│       ├── __init__.py
│       ├── constant.py
│       ├── enum.py
│       ├── schema.py
│       ├── helper.py
│       ├── repository.py
│       └── service.py
├── api/
│   └── v1/
│       └── auth/
│           ├── __init__.py
│           ├── request.py
│           ├── response.py
│           └── routes.py
├── migrations/
│   ├── 0001_create_users.sql
│   └── apply.py
├── core/
│   └── config/settings.py       # modified — new fields
└── tests/
    ├── app/
    │   ├── llm/
    │   │   ├── test_openai_provider.py
    │   │   ├── test_anthropic_provider.py
    │   │   ├── test_gemini_provider.py
    │   │   ├── test_ollama_provider.py
    │   │   └── test_registry.py
    │   ├── vectorstore/
    │   │   └── test_store.py
    │   ├── ingestion/
    │   │   └── test_simple_text.py
    │   └── auth/
    │       ├── test_helper.py
    │       ├── test_repository.py
    │       └── test_service.py
    └── api/
        └── auth/
            └── test_routes.py
```

---

### Task 1: Settings additions for Phase 1

**Files:**
- Modify: `backend/core/config/settings.py`
- Modify: `backend/.env.example`
- Test: `backend/tests/core/test_settings.py` (add cases, don't remove existing ones)

**Interfaces:**
- Consumes: nothing new.
- Produces: `Settings` gains `openai_api_key: Optional[str] = None`, `anthropic_api_key: Optional[str] = None`, `gemini_api_key: Optional[str] = None`, `ollama_host: str = "http://localhost:11434"`, `chroma_persist_dir: str = "./data/chroma"`. Every LLM adapter and the vector store read these via `get_settings()`.

- [ ] **Step 1: Write the failing test**

Add to `backend/tests/core/test_settings.py` (keep the existing two tests, add this one):
```python
def test_settings_has_phase1_defaults(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    get_settings.cache_clear()

    settings = get_settings()

    assert settings.openai_api_key is None
    assert settings.anthropic_api_key is None
    assert settings.gemini_api_key is None
    assert settings.ollama_host == "http://localhost:11434"
    assert settings.chroma_persist_dir == "./data/chroma"
```

- [ ] **Step 2: Run test to verify it fails**

Run (from `backend/`): `pytest tests/core/test_settings.py -v`
Expected: FAIL with `AttributeError: 'Settings' object has no attribute 'openai_api_key'`.

- [ ] **Step 3: Write minimal implementation**

Read `backend/core/config/settings.py` first to see its exact current content, then add these fields to the `Settings` class body (alongside the existing fields, order doesn't matter):
```python
    openai_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    gemini_api_key: Optional[str] = None
    ollama_host: str = "http://localhost:11434"
    chroma_persist_dir: str = "./data/chroma"
```
(`Optional` is already imported in that file from Phase 0 — confirm, don't re-import if already present.)

Add to `backend/.env.example`:
```
OPENAI_API_KEY=
ANTHROPIC_API_KEY=
GEMINI_API_KEY=
OLLAMA_HOST=http://localhost:11434
CHROMA_PERSIST_DIR=./data/chroma
```

Add to the root `.gitignore` (check it doesn't already have this — Phase 0's didn't need it): `data/`

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/core/test_settings.py -v`
Expected: 3 passed (2 from Phase 0 + this new one).

- [ ] **Step 5: Commit**

```bash
git add backend/core/config/settings.py backend/.env.example backend/tests/core/test_settings.py .gitignore
git commit -m "feat(backend): add Phase 1 settings (LLM keys, Ollama host, Chroma dir)"
```

---

### Task 2: `app/llm/base.py` — provider interface

**Files:**
- Create: `backend/app/llm/__init__.py` (empty)
- Create: `backend/app/llm/base.py`

**Interfaces:**
- Produces: `ChatMessage` (dataclass: `role: str`, `content: str`), `CompletionResult` (dataclass: `text: str`, `provider: str`, `model: str`), `LLMProvider` (ABC with class attrs `name: str`, `default_model: str`, and abstract method `complete(self, messages: list[ChatMessage], model: str | None = None) -> CompletionResult`). Every adapter (Tasks 3–6) subclasses this.

- [ ] **Step 1: Write the failing test**

`backend/tests/app/llm/test_base.py` (also create `backend/tests/app/__init__.py`, `backend/tests/app/llm/__init__.py` — empty, make the packages importable):
```python
import pytest

from app.llm.base import ChatMessage, CompletionResult, LLMProvider


def test_llm_provider_is_abstract():
    with pytest.raises(TypeError):
        LLMProvider()


def test_chat_message_holds_role_and_content():
    msg = ChatMessage(role="user", content="hello")
    assert msg.role == "user"
    assert msg.content == "hello"


def test_completion_result_holds_text_provider_model():
    result = CompletionResult(text="hi there", provider="ollama", model="qwen3.5:4b")
    assert result.text == "hi there"
    assert result.provider == "ollama"
    assert result.model == "qwen3.5:4b"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/app/llm/test_base.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app'`.

- [ ] **Step 3: Write minimal implementation**

`backend/app/llm/base.py`:
```python
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass
class ChatMessage:
    role: str
    content: str


@dataclass
class CompletionResult:
    text: str
    provider: str
    model: str


class LLMProvider(ABC):
    name: str
    default_model: str

    @abstractmethod
    def complete(self, messages: list[ChatMessage], model: Optional[str] = None) -> CompletionResult:
        """Send messages to the provider and return a single completion."""
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/app/llm/test_base.py -v`
Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/app/__init__.py backend/app/llm/__init__.py backend/app/llm/base.py backend/tests/app/__init__.py backend/tests/app/llm/__init__.py backend/tests/app/llm/test_base.py
git commit -m "feat(backend): add LLMProvider abstraction"
```
(`backend/app/__init__.py` doesn't exist yet either — create it empty in this task, it's the first thing under `app/`.)

---

### Task 3: OpenAI adapter

**Files:**
- Create: `backend/app/llm/openai_provider.py`
- Test: `backend/tests/app/llm/test_openai_provider.py`

**Interfaces:**
- Consumes: `ChatMessage`, `CompletionResult`, `LLMProvider` from Task 2.
- Produces: `OpenAIProvider(api_key: str)` with `name = "openai"`, `default_model = "gpt-4o-mini"`, implementing `complete()`.

- [ ] **Step 1: Add the dependency**

In `backend/pyproject.toml`'s `dependencies` list, add `"openai>=1.68"`. Then `pip install -e ".[dev]"` from `backend/`.

- [ ] **Step 2: Write the test (live call, skipped if no API key)**

```python
import os

import pytest

from app.llm.base import ChatMessage
from app.llm.openai_provider import OpenAIProvider

pytestmark = pytest.mark.skipif(
    not os.environ.get("OPENAI_API_KEY"),
    reason="OPENAI_API_KEY not set — set it in backend/.env to run this live test",
)


def test_openai_complete_returns_text():
    provider = OpenAIProvider(api_key=os.environ["OPENAI_API_KEY"])

    result = provider.complete([ChatMessage(role="user", content="Say the word 'pong' and nothing else.")])

    assert result.provider == "openai"
    assert "pong" in result.text.lower()
```

- [ ] **Step 3: Run test to verify it's skipped or fails**

Run: `pytest tests/app/llm/test_openai_provider.py -v`
Expected: `SKIPPED (OPENAI_API_KEY not set...)` if you have no key configured — that's correct, not a failure. If you added a key, expect a collection/import error first (`ModuleNotFoundError: No module named 'app.llm.openai_provider'`) since the file doesn't exist yet.

- [ ] **Step 4: Write minimal implementation**

`backend/app/llm/openai_provider.py`:
```python
from typing import Optional

from openai import OpenAI

from app.llm.base import ChatMessage, CompletionResult, LLMProvider


class OpenAIProvider(LLMProvider):
    name = "openai"
    default_model = "gpt-4o-mini"

    def __init__(self, api_key: str) -> None:
        self._client = OpenAI(api_key=api_key)

    def complete(self, messages: list[ChatMessage], model: Optional[str] = None) -> CompletionResult:
        chosen_model = model or self.default_model
        response = self._client.chat.completions.create(
            model=chosen_model,
            messages=[{"role": m.role, "content": m.content} for m in messages],
        )
        return CompletionResult(text=response.choices[0].message.content, provider=self.name, model=chosen_model)
```

- [ ] **Step 5: Run test**

Run: `pytest tests/app/llm/test_openai_provider.py -v`
Expected: `SKIPPED` (no key) or `1 passed` (if you added `OPENAI_API_KEY` to `backend/.env` and it's exported into your shell/pytest env — pydantic-settings reads `.env` for `Settings`, but this test reads `os.environ` directly per the skipif condition, so export it in your shell too if you want to run this specific test: `export OPENAI_API_KEY=sk-...`).

- [ ] **Step 6: Commit**

```bash
git add backend/pyproject.toml backend/app/llm/openai_provider.py backend/tests/app/llm/test_openai_provider.py
git commit -m "feat(backend): add OpenAI LLM adapter"
```

---

### Task 4: Anthropic adapter

**Files:**
- Create: `backend/app/llm/anthropic_provider.py`
- Test: `backend/tests/app/llm/test_anthropic_provider.py`

**Interfaces:**
- Consumes: `ChatMessage`, `CompletionResult`, `LLMProvider` from Task 2.
- Produces: `AnthropicProvider(api_key: str)` with `name = "anthropic"`, `default_model = "claude-haiku-4-5"`, implementing `complete()`.

- [ ] **Step 1: Add the dependency**

In `backend/pyproject.toml`, add `"anthropic>=0.40"`. Then `pip install -e ".[dev]"`.

- [ ] **Step 2: Write the test**

```python
import os

import pytest

from app.llm.base import ChatMessage
from app.llm.anthropic_provider import AnthropicProvider

pytestmark = pytest.mark.skipif(
    not os.environ.get("ANTHROPIC_API_KEY"),
    reason="ANTHROPIC_API_KEY not set — set it in backend/.env to run this live test",
)


def test_anthropic_complete_returns_text():
    provider = AnthropicProvider(api_key=os.environ["ANTHROPIC_API_KEY"])

    result = provider.complete([ChatMessage(role="user", content="Say the word 'pong' and nothing else.")])

    assert result.provider == "anthropic"
    assert "pong" in result.text.lower()


def test_anthropic_complete_uses_system_message():
    provider = AnthropicProvider(api_key=os.environ["ANTHROPIC_API_KEY"])

    result = provider.complete([
        ChatMessage(role="system", content="You only ever respond with the single word: banana."),
        ChatMessage(role="user", content="What is your favorite fruit?"),
    ])

    assert "banana" in result.text.lower()
```

- [ ] **Step 3: Run test to verify it's skipped or fails**

Run: `pytest tests/app/llm/test_anthropic_provider.py -v`
Expected: `SKIPPED` (no key) or `ModuleNotFoundError` (file doesn't exist yet).

- [ ] **Step 4: Write minimal implementation**

`backend/app/llm/anthropic_provider.py`:
```python
from typing import Optional

from anthropic import Anthropic

from app.llm.base import ChatMessage, CompletionResult, LLMProvider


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
        response = self._client.messages.create(**kwargs)
        return CompletionResult(text=response.content[0].text, provider=self.name, model=chosen_model)
```

- [ ] **Step 5: Run test**

Run: `pytest tests/app/llm/test_anthropic_provider.py -v`
Expected: `SKIPPED` (2) or `2 passed`.

- [ ] **Step 6: Commit**

```bash
git add backend/pyproject.toml backend/app/llm/anthropic_provider.py backend/tests/app/llm/test_anthropic_provider.py
git commit -m "feat(backend): add Anthropic LLM adapter"
```

---

### Task 5: Gemini adapter

**Files:**
- Create: `backend/app/llm/gemini_provider.py`
- Test: `backend/tests/app/llm/test_gemini_provider.py`

**Interfaces:**
- Consumes: `ChatMessage`, `CompletionResult`, `LLMProvider` from Task 2.
- Produces: `GeminiProvider(api_key: str)` with `name = "gemini"`, `default_model = "gemini-2.5-flash"`, implementing `complete()`.

**Note:** the Gemini SDK's `generate_content` takes a single `contents` string/list, not a role-tagged messages array like the others. This adapter flattens `messages` into one prompt string (`"role: content"` per line) — a deliberate simplification for "get a completion," not a bug. Multi-turn per-provider nuance is Phase 2+'s problem if it ever matters.

- [ ] **Step 1: Add the dependency**

In `backend/pyproject.toml`, add `"google-genai>=1.0"`. Then `pip install -e ".[dev]"`.

- [ ] **Step 2: Write the test**

```python
import os

import pytest

from app.llm.base import ChatMessage
from app.llm.gemini_provider import GeminiProvider

pytestmark = pytest.mark.skipif(
    not os.environ.get("GEMINI_API_KEY"),
    reason="GEMINI_API_KEY not set — set it in backend/.env to run this live test",
)


def test_gemini_complete_returns_text():
    provider = GeminiProvider(api_key=os.environ["GEMINI_API_KEY"])

    result = provider.complete([ChatMessage(role="user", content="Say the word 'pong' and nothing else.")])

    assert result.provider == "gemini"
    assert "pong" in result.text.lower()
```

- [ ] **Step 3: Run test to verify it's skipped or fails**

Run: `pytest tests/app/llm/test_gemini_provider.py -v`
Expected: `SKIPPED` (no key) or `ModuleNotFoundError` (file doesn't exist yet).

- [ ] **Step 4: Write minimal implementation**

`backend/app/llm/gemini_provider.py`:
```python
from typing import Optional

from google import genai

from app.llm.base import ChatMessage, CompletionResult, LLMProvider


class GeminiProvider(LLMProvider):
    name = "gemini"
    default_model = "gemini-2.5-flash"

    def __init__(self, api_key: str) -> None:
        self._client = genai.Client(api_key=api_key)

    def complete(self, messages: list[ChatMessage], model: Optional[str] = None) -> CompletionResult:
        chosen_model = model or self.default_model
        prompt = "\n\n".join(f"{m.role}: {m.content}" for m in messages)
        response = self._client.models.generate_content(model=chosen_model, contents=prompt)
        return CompletionResult(text=response.text, provider=self.name, model=chosen_model)
```

- [ ] **Step 5: Run test**

Run: `pytest tests/app/llm/test_gemini_provider.py -v`
Expected: `SKIPPED` or `1 passed`.

- [ ] **Step 6: Commit**

```bash
git add backend/pyproject.toml backend/app/llm/gemini_provider.py backend/tests/app/llm/test_gemini_provider.py
git commit -m "feat(backend): add Gemini LLM adapter"
```

---

### Task 6: Ollama adapter (live-verified, no key needed)

**Precondition:** Ollama is running locally (it already is on this machine) with the `qwen3.5:4b` model pulled (`ollama list` already shows it). This is the one adapter Phase 1's tests exercise for real, every run, no skip.

**Files:**
- Create: `backend/app/llm/ollama_provider.py`
- Test: `backend/tests/app/llm/test_ollama_provider.py`

**Interfaces:**
- Consumes: `ChatMessage`, `CompletionResult`, `LLMProvider` from Task 2.
- Produces: `OllamaProvider(host: str = "http://localhost:11434")` with `name = "ollama"`, `default_model = "qwen3.5:4b"`, implementing `complete()`.

- [ ] **Step 1: Add the dependency**

In `backend/pyproject.toml`, add `"ollama>=0.4"`. Then `pip install -e ".[dev]"`.

- [ ] **Step 2: Write the failing test**

```python
from app.llm.base import ChatMessage
from app.llm.ollama_provider import OllamaProvider


def test_ollama_complete_returns_text():
    provider = OllamaProvider()

    result = provider.complete([ChatMessage(role="user", content="Reply with exactly one word: pong")])

    assert result.provider == "ollama"
    assert result.model == "qwen3.5:4b"
    assert len(result.text) > 0
```

- [ ] **Step 3: Run test to verify it fails**

Run: `pytest tests/app/llm/test_ollama_provider.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.llm.ollama_provider'`.

- [ ] **Step 4: Write minimal implementation**

`backend/app/llm/ollama_provider.py`:
```python
from typing import Optional

from ollama import Client

from app.llm.base import ChatMessage, CompletionResult, LLMProvider


class OllamaProvider(LLMProvider):
    name = "ollama"
    default_model = "qwen3.5:4b"

    def __init__(self, host: str = "http://localhost:11434") -> None:
        self._client = Client(host=host)

    def complete(self, messages: list[ChatMessage], model: Optional[str] = None) -> CompletionResult:
        chosen_model = model or self.default_model
        response = self._client.chat(
            model=chosen_model,
            messages=[{"role": m.role, "content": m.content} for m in messages],
        )
        return CompletionResult(text=response.message.content, provider=self.name, model=chosen_model)
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/app/llm/test_ollama_provider.py -v`
Expected: 1 passed. (This is a real local model call — it may take a few seconds. If it fails with a connection error, run `ollama serve` first; if it fails with a model-not-found error, run `ollama pull qwen3.5:4b`.)

- [ ] **Step 6: Commit**

```bash
git add backend/pyproject.toml backend/app/llm/ollama_provider.py backend/tests/app/llm/test_ollama_provider.py
git commit -m "feat(backend): add Ollama LLM adapter (live-verified, local, no key)"
```

---

### Task 7: Provider registry

**Files:**
- Create: `backend/app/llm/registry.py`
- Test: `backend/tests/app/llm/test_registry.py`

**Interfaces:**
- Consumes: `get_settings()` from `core.config`; all 4 provider classes from Tasks 3–6.
- Produces: `get_provider(name: str) -> LLMProvider`, raising `ValueError` for an unknown name. This is what Phase 2's `app/chat/service.py` calls to resolve a user's chosen provider by string name.

- [ ] **Step 1: Write the failing test**

```python
import pytest

from app.llm.anthropic_provider import AnthropicProvider
from app.llm.gemini_provider import GeminiProvider
from app.llm.ollama_provider import OllamaProvider
from app.llm.openai_provider import OpenAIProvider
from app.llm.registry import get_provider


def test_get_provider_ollama_needs_no_key(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    from core.config import get_settings
    get_settings.cache_clear()

    provider = get_provider("ollama")

    assert isinstance(provider, OllamaProvider)


def test_get_provider_returns_correct_types(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-fake")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-fake")
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    from core.config import get_settings
    get_settings.cache_clear()

    assert isinstance(get_provider("openai"), OpenAIProvider)
    assert isinstance(get_provider("anthropic"), AnthropicProvider)
    assert isinstance(get_provider("gemini"), GeminiProvider)


def test_get_provider_raises_on_unknown_name(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    from core.config import get_settings
    get_settings.cache_clear()

    with pytest.raises(ValueError):
        get_provider("not-a-real-provider")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/app/llm/test_registry.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.llm.registry'`.

- [ ] **Step 3: Write minimal implementation**

`backend/app/llm/registry.py`:
```python
from app.llm.anthropic_provider import AnthropicProvider
from app.llm.base import LLMProvider
from app.llm.gemini_provider import GeminiProvider
from app.llm.ollama_provider import OllamaProvider
from app.llm.openai_provider import OpenAIProvider
from core.config import get_settings


def get_provider(name: str) -> LLMProvider:
    settings = get_settings()
    if name == "openai":
        return OpenAIProvider(api_key=settings.openai_api_key)
    if name == "anthropic":
        return AnthropicProvider(api_key=settings.anthropic_api_key)
    if name == "gemini":
        return GeminiProvider(api_key=settings.gemini_api_key)
    if name == "ollama":
        return OllamaProvider(host=settings.ollama_host)
    raise ValueError(f"Unknown LLM provider: {name}")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/app/llm/test_registry.py -v`
Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/app/llm/registry.py backend/tests/app/llm/test_registry.py
git commit -m "feat(backend): add LLM provider registry"
```

---

### Task 8: Vector store (Chroma + Ollama embeddings)

**Files:**
- Create: `backend/app/vectorstore/__init__.py` (empty)
- Create: `backend/app/vectorstore/embedding.py`
- Create: `backend/app/vectorstore/store.py`
- Test: `backend/tests/app/vectorstore/__init__.py` (empty), `backend/tests/app/vectorstore/test_store.py`

**Interfaces:**
- Consumes: `get_settings()` from `core.config` (for `chroma_persist_dir`); Ollama's `nomic-embed-text` model (already pulled locally) for embeddings.
- Produces: `VectorStore(source_id: str)` with `.add(ids: list[str], documents: list[str], metadatas: list[dict] | None = None) -> None`, `.query(query_text: str, n_results: int = 5) -> list[dict]` (each dict: `id`, `document`, `metadata`, `distance`), `.delete(ids: list[str]) -> None`. Phase 2's ingestion pipeline calls `.add()` per chunk-batch and `.query()` per retrieval request — this exact signature is what those callers are written against.

- [ ] **Step 1: Add the dependency**

In `backend/pyproject.toml`, add `"chromadb>=0.5"`. Then `pip install -e ".[dev]"`.

- [ ] **Step 2: Write the failing test**

`backend/tests/app/vectorstore/test_store.py`:
```python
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
```

- [ ] **Step 3: Run test to verify it fails**

Run: `pytest tests/app/vectorstore/test_store.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.vectorstore.store'`.

- [ ] **Step 4: Write minimal implementation**

`backend/app/vectorstore/embedding.py`:
```python
from chromadb import Documents, EmbeddingFunction, Embeddings
from ollama import Client

from core.config import get_settings


class OllamaEmbeddingFunction(EmbeddingFunction):
    def __init__(self, model: str = "nomic-embed-text") -> None:
        self._client = Client(host=get_settings().ollama_host)
        self._model = model

    def __call__(self, input: Documents) -> Embeddings:
        response = self._client.embed(model=self._model, input=list(input))
        return response.embeddings
```

`backend/app/vectorstore/store.py`:
```python
from typing import Optional

import chromadb

from app.vectorstore.embedding import OllamaEmbeddingFunction
from core.config import get_settings

_client: Optional[chromadb.ClientAPI] = None


def get_chroma_client() -> chromadb.ClientAPI:
    global _client
    if _client is None:
        _client = chromadb.PersistentClient(path=get_settings().chroma_persist_dir)
    return _client


class VectorStore:
    def __init__(self, source_id: str) -> None:
        client = get_chroma_client()
        self._collection = client.get_or_create_collection(
            name=f"source_{source_id}",
            embedding_function=OllamaEmbeddingFunction(),
        )

    def add(self, ids: list[str], documents: list[str], metadatas: Optional[list[dict]] = None) -> None:
        self._collection.add(ids=ids, documents=documents, metadatas=metadatas)

    def query(self, query_text: str, n_results: int = 5) -> list[dict]:
        result = self._collection.query(query_texts=[query_text], n_results=n_results)
        hits = []
        for i in range(len(result["ids"][0])):
            hits.append({
                "id": result["ids"][0][i],
                "document": result["documents"][0][i],
                "metadata": result["metadatas"][0][i] if result.get("metadatas") else None,
                "distance": result["distances"][0][i] if result.get("distances") else None,
            })
        return hits

    def delete(self, ids: list[str]) -> None:
        self._collection.delete(ids=ids)
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/app/vectorstore/test_store.py -v`
Expected: 1 passed. (Real Chroma + real Ollama embedding call — may take a couple seconds.)

- [ ] **Step 6: Commit**

```bash
git add backend/pyproject.toml backend/app/vectorstore backend/tests/app/vectorstore
git commit -m "feat(backend): add Chroma vector store with Ollama embeddings"
```

---

### Task 9: Ingestion contract + test source

**Files:**
- Create: `backend/app/ingestion/__init__.py` (empty)
- Create: `backend/app/ingestion/base.py`
- Create: `backend/app/ingestion/simple_text.py`
- Test: `backend/tests/app/ingestion/__init__.py` (empty), `backend/tests/app/ingestion/test_simple_text.py`

**Interfaces:**
- Produces: `Chunk` (dataclass: `text: str`, `metadata: dict`), `IngestionSource` (ABC, abstract `extract(self, raw: str) -> list[Chunk]`), `SimpleTextSource` (concrete `IngestionSource` splitting on blank lines — a stand-in until Phase 2's `pdf.py`/`youtube.py` implement the same contract against real sources).
- Consumes: `VectorStore` from Task 8, to prove the full ingest→embed→retrieve path works end to end.

- [ ] **Step 1: Write the failing test**

`backend/tests/app/ingestion/test_simple_text.py`:
```python
from app.ingestion.simple_text import SimpleTextSource


def test_extract_splits_on_blank_lines():
    source = SimpleTextSource()

    chunks = source.extract("First paragraph.\n\nSecond paragraph.\n\n\nThird paragraph.")

    assert len(chunks) == 3
    assert chunks[0].text == "First paragraph."
    assert chunks[0].metadata == {"chunk_index": 0}
    assert chunks[2].text == "Third paragraph."
    assert chunks[2].metadata == {"chunk_index": 2}


def test_extract_ignores_empty_input():
    source = SimpleTextSource()

    chunks = source.extract("   \n\n  \n")

    assert chunks == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/app/ingestion/test_simple_text.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.ingestion.simple_text'`.

- [ ] **Step 3: Write minimal implementation**

`backend/app/ingestion/base.py`:
```python
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class Chunk:
    text: str
    metadata: dict


class IngestionSource(ABC):
    @abstractmethod
    def extract(self, raw: str) -> list[Chunk]:
        """Extract raw content into chunks ready for embedding."""
```

`backend/app/ingestion/simple_text.py`:
```python
from app.ingestion.base import Chunk, IngestionSource


class SimpleTextSource(IngestionSource):
    def extract(self, raw: str) -> list[Chunk]:
        paragraphs = [p.strip() for p in raw.split("\n\n") if p.strip()]
        return [Chunk(text=p, metadata={"chunk_index": i}) for i, p in enumerate(paragraphs)]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/app/ingestion/test_simple_text.py -v`
Expected: 2 passed.

- [ ] **Step 5: Write the ingestion→vectorstore integration test**

`backend/tests/app/ingestion/test_ingest_to_vectorstore.py`:
```python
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
```

- [ ] **Step 6: Run the integration test**

Run: `pytest tests/app/ingestion/test_ingest_to_vectorstore.py -v`
Expected: 1 passed.

- [ ] **Step 7: Commit**

```bash
git add backend/app/ingestion backend/tests/app/ingestion
git commit -m "feat(backend): add ingestion source contract and ingest-to-vectorstore proof"
```

---

### Task 10: Migrations runner + users table

**Files:**
- Create: `backend/migrations/0001_create_users.sql`
- Create: `backend/migrations/apply.py`
- Test: `backend/tests/migrations/__init__.py` (empty), `backend/tests/migrations/test_apply.py`

**Interfaces:**
- Consumes: `get_db_client()` from `core.db`.
- Produces: a `public.users` table (columns: `id VARCHAR(32) PRIMARY KEY`, `email VARCHAR(255) NOT NULL UNIQUE`, `password_hash TEXT NOT NULL`, `created_by`, `updated_by VARCHAR(64)`, `created_at`, `updated_at TIMESTAMPTZ NOT NULL DEFAULT now()`, `deleted_at TIMESTAMPTZ`), and `apply_all() -> None` — idempotent, safe to run repeatedly. `app/auth/repository.py` (Task 12) is written against this exact schema.

- [ ] **Step 1: Write the migration SQL**

`backend/migrations/0001_create_users.sql`:
```sql
CREATE TABLE IF NOT EXISTS public.users (
    id VARCHAR(32) PRIMARY KEY,
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_by VARCHAR(64),
    updated_by VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ
);
```

- [ ] **Step 2: Write the failing test**

`backend/tests/migrations/test_apply.py`:
```python
from core.db import get_db_client
from migrations.apply import apply_all


def test_apply_all_creates_users_table():
    apply_all()

    client = get_db_client()
    cols, rows = client.fetch(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' AND table_name = 'users'"
    )
    column_names = {row[0] for row in rows}

    assert "id" in column_names
    assert "email" in column_names
    assert "password_hash" in column_names
    assert "deleted_at" in column_names


def test_apply_all_is_idempotent():
    apply_all()
    apply_all()  # must not raise

    client = get_db_client()
    _, rows = client.fetch("SELECT filename FROM public._migrations WHERE filename = %s", ["0001_create_users.sql"])
    assert len(rows) == 1
```

- [ ] **Step 3: Run test to verify it fails**

Run (from `backend/`): `pytest tests/migrations/test_apply.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'migrations'`.

- [ ] **Step 4: Write minimal implementation**

`backend/migrations/__init__.py` (empty — makes it importable).

`backend/migrations/apply.py`:
```python
from pathlib import Path

from core.db import get_db_client

MIGRATIONS_DIR = Path(__file__).parent


def _applied_migrations(client) -> set[str]:
    client.execute(
        "CREATE TABLE IF NOT EXISTS public._migrations "
        "(filename TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"
    )
    _, rows = client.fetch("SELECT filename FROM public._migrations")
    return {row[0] for row in rows}


def apply_all() -> None:
    client = get_db_client()
    done = _applied_migrations(client)
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if path.name in done:
            continue
        client.execute(path.read_text())
        client.execute("INSERT INTO public._migrations (filename) VALUES (%s)", [path.name])


if __name__ == "__main__":
    apply_all()
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/migrations/test_apply.py -v`
Expected: 2 passed.

- [ ] **Step 6: Commit**

```bash
git add backend/migrations backend/tests/migrations
git commit -m "feat(backend): add SQL-file migration runner and users table"
```

---

### Task 11: `app/auth` — constant, enum, schema, helper

**Files:**
- Create: `backend/app/auth/__init__.py` (empty)
- Create: `backend/app/auth/constant.py`
- Create: `backend/app/auth/enum.py`
- Create: `backend/app/auth/schema.py`
- Create: `backend/app/auth/helper.py`
- Test: `backend/tests/app/auth/__init__.py` (empty), `backend/tests/app/auth/test_helper.py`

**Note:** no `mapping.py` — module-architecture.md's `mapping.py` holds static ID→display-name lookup dicts, and `users` has no such lookup. Skipping an empty file here is the same call Phase 0 made for modules with nothing to put in a given layer.

**Interfaces:**
- Produces: `UserSchema` (dataclass: `id: str`, `email: str`, `password_hash: str`, `created_by/updated_by: Optional[str] = None`, `created_at/updated_at/deleted_at: Optional[datetime] = None`), `SortOrder(str, Enum)`, `generate_id() -> str`, `safe_sort_column(sort_by: str) -> str`, `hash_password(password: str) -> str`, `verify_password(password: str, password_hash: str) -> bool`. Tasks 12–13 build on all of these.

- [ ] **Step 1: Add the dependency**

In `backend/pyproject.toml`, add `"bcrypt>=4.2"`. Then `pip install -e ".[dev]"`.

- [ ] **Step 2: Write the failing test**

`backend/tests/app/auth/test_helper.py`:
```python
from app.auth.helper import generate_id, hash_password, safe_sort_column, verify_password


def test_generate_id_is_32_hex_chars():
    id_value = generate_id()

    assert len(id_value) == 32
    assert all(c in "0123456789abcdef" for c in id_value)


def test_generate_id_is_unique():
    assert generate_id() != generate_id()


def test_safe_sort_column_allows_whitelisted():
    assert safe_sort_column("email") == "EMAIL"


def test_safe_sort_column_rejects_unknown():
    assert safe_sort_column("password_hash; DROP TABLE users;") == "CREATED_AT"


def test_hash_and_verify_password_round_trip():
    hashed = hash_password("correct horse battery staple")

    assert verify_password("correct horse battery staple", hashed) is True
    assert verify_password("wrong password", hashed) is False


def test_hash_password_never_stores_plaintext():
    hashed = hash_password("my-password")

    assert "my-password" not in hashed
```

- [ ] **Step 3: Run test to verify it fails**

Run: `pytest tests/app/auth/test_helper.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.auth'`.

- [ ] **Step 4: Write minimal implementation**

`backend/app/auth/constant.py`:
```python
SCHEMA_NAME = "public"
USERS_TABLE = f"{SCHEMA_NAME}.users"

DEFAULT_PAGE = 1
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100
DEFAULT_SORT_COLUMN = "CREATED_AT"

ALLOWED_SORT_COLUMNS: frozenset[str] = frozenset({"CREATED_AT", "UPDATED_AT", "EMAIL"})
```

`backend/app/auth/enum.py`:
```python
from enum import Enum


class SortOrder(str, Enum):
    ASC = "asc"
    DESC = "desc"
```

`backend/app/auth/schema.py`:
```python
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class UserSchema:
    id: str
    email: str
    password_hash: str
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None
```

`backend/app/auth/helper.py`:
```python
import hashlib
import uuid

import bcrypt

from app.auth.constant import ALLOWED_SORT_COLUMNS, DEFAULT_SORT_COLUMN


def generate_id() -> str:
    return hashlib.sha256(uuid.uuid4().bytes).hexdigest()[:32]


def safe_sort_column(sort_by: str) -> str:
    col = sort_by.upper()
    return col if col in ALLOWED_SORT_COLUMNS else DEFAULT_SORT_COLUMN


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/app/auth/test_helper.py -v`
Expected: 6 passed.

- [ ] **Step 6: Commit**

```bash
git add backend/pyproject.toml backend/app/auth/__init__.py backend/app/auth/constant.py backend/app/auth/enum.py backend/app/auth/schema.py backend/app/auth/helper.py backend/tests/app/auth/__init__.py backend/tests/app/auth/test_helper.py
git commit -m "feat(backend): add app/auth constant/enum/schema/helper layers"
```

---

### Task 12: `app/auth/repository.py`

**Precondition:** Task 10's migration has been applied (`python -m migrations.apply` from `backend/`, or the test suite's own fixture — see Step 2) so `public.users` exists.

**Files:**
- Create: `backend/app/auth/repository.py`
- Test: `backend/tests/app/auth/test_repository.py`

**Interfaces:**
- Consumes: `UserSchema` from Task 11; `DBClient` from `core.db` (any object with `.execute()`/`.fetch()`).
- Produces: `UserRepository` with `insert(client, user: UserSchema) -> UserSchema`, `get_by_email(client, email: str) -> Optional[UserSchema]`, `get_by_id(client, id: str) -> Optional[UserSchema]`. Task 13's service calls all three by these exact names. No `soft_delete`/`update`/`get_all` — nothing in this phase calls them (YAGNI); add them in the phase that needs them.

- [ ] **Step 1: Write the failing test**

`backend/tests/app/auth/test_repository.py`:
```python
import uuid

from app.auth.helper import generate_id, hash_password
from app.auth.repository import UserRepository
from app.auth.schema import UserSchema
from core.db import get_db_client
from migrations.apply import apply_all


def _make_user(email: str) -> UserSchema:
    return UserSchema(
        id=generate_id(),
        email=email,
        password_hash=hash_password("test-password"),
        created_by="test",
        updated_by="test",
    )


def test_insert_and_get_by_id_round_trip():
    apply_all()
    client = get_db_client()
    repo = UserRepository()
    email = f"user-{uuid.uuid4().hex}@example.com"

    inserted = repo.insert(client, _make_user(email))
    fetched = repo.get_by_id(client, inserted.id)

    assert fetched is not None
    assert fetched.id == inserted.id
    assert fetched.email == email
    assert fetched.created_at is not None


def test_get_by_email_finds_inserted_user():
    apply_all()
    client = get_db_client()
    repo = UserRepository()
    email = f"user-{uuid.uuid4().hex}@example.com"
    repo.insert(client, _make_user(email))

    found = repo.get_by_email(client, email)

    assert found is not None
    assert found.email == email


def test_get_by_email_returns_none_for_unknown():
    apply_all()
    client = get_db_client()
    repo = UserRepository()

    assert repo.get_by_email(client, "nobody-here@example.com") is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/app/auth/test_repository.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.auth.repository'`.

- [ ] **Step 3: Write minimal implementation**

`backend/app/auth/repository.py`:
```python
from typing import Optional

from app.auth.constant import USERS_TABLE
from app.auth.schema import UserSchema


def _row_to_dict(cols: list[str], row: tuple) -> dict:
    return dict(zip(cols, row))


def _dict_to_user(r: dict) -> UserSchema:
    return UserSchema(
        id=r["id"],
        email=r["email"],
        password_hash=r["password_hash"],
        created_by=r.get("created_by"),
        updated_by=r.get("updated_by"),
        created_at=r.get("created_at"),
        updated_at=r.get("updated_at"),
        deleted_at=r.get("deleted_at"),
    )


class UserRepository:
    def insert(self, client, user: UserSchema) -> UserSchema:
        sql = f"""
            INSERT INTO {USERS_TABLE} (id, email, password_hash, created_by, updated_by)
            VALUES (%s, %s, %s, %s, %s)
        """
        client.execute(sql, [user.id, user.email, user.password_hash, user.created_by, user.updated_by])
        return self.get_by_id(client, user.id)

    def get_by_email(self, client, email: str) -> Optional[UserSchema]:
        sql = f"SELECT * FROM {USERS_TABLE} WHERE email = %s AND deleted_at IS NULL"
        cols, rows = client.fetch(sql, [email])
        if not rows:
            return None
        return _dict_to_user(_row_to_dict(cols, rows[0]))

    def get_by_id(self, client, id: str) -> Optional[UserSchema]:
        sql = f"SELECT * FROM {USERS_TABLE} WHERE id = %s AND deleted_at IS NULL"
        cols, rows = client.fetch(sql, [id])
        if not rows:
            return None
        return _dict_to_user(_row_to_dict(cols, rows[0]))
```

Note: `insert()` uses `execute()` (which has try/except/rollback per Phase 0) for the write, then a separate `get_by_id()` read for the result — deliberately avoiding `fetch()` with `RETURNING` for a write, since `fetch()` has no rollback-on-failure of its own. This is what the Global Constraints section's invariant-6 note means in practice.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/app/auth/test_repository.py -v`
Expected: 3 passed. (Real Postgres writes/reads.)

- [ ] **Step 5: Commit**

```bash
git add backend/app/auth/repository.py backend/tests/app/auth/test_repository.py
git commit -m "feat(backend): add UserRepository (insert, get_by_email, get_by_id)"
```

---

### Task 13: `app/auth/service.py`

**Files:**
- Create: `backend/app/auth/service.py`
- Test: `backend/tests/app/auth/test_service.py`

**Interfaces:**
- Consumes: `UserRepository` from Task 12; `generate_id`, `hash_password`, `verify_password` from Task 11's helper; `create_access_token` from `core.security` (Phase 0).
- Produces: `UserService` with `register(client, email: str, password: str) -> UserSchema` (raises `ValueError` if email taken), `login(client, email: str, password: str) -> Optional[str]` (returns a JWT or `None`), `get_current_user(client, user_id: str) -> Optional[UserSchema]`. Task 14's route module calls all three by these exact names.

- [ ] **Step 1: Write the failing test**

`backend/tests/app/auth/test_service.py`:
```python
import uuid

import pytest

from app.auth.service import UserService
from core.db import get_db_client
from core.security import decode_access_token
from migrations.apply import apply_all


def test_register_creates_a_user():
    apply_all()
    client = get_db_client()
    service = UserService()
    email = f"user-{uuid.uuid4().hex}@example.com"

    user = service.register(client, email, "test-password")

    assert user.email == email
    assert user.password_hash != "test-password"


def test_register_rejects_duplicate_email():
    apply_all()
    client = get_db_client()
    service = UserService()
    email = f"user-{uuid.uuid4().hex}@example.com"
    service.register(client, email, "test-password")

    with pytest.raises(ValueError):
        service.register(client, email, "another-password")


def test_login_returns_valid_jwt_for_correct_password():
    apply_all()
    client = get_db_client()
    service = UserService()
    email = f"user-{uuid.uuid4().hex}@example.com"
    registered = service.register(client, email, "test-password")

    token = service.login(client, email, "test-password")

    assert token is not None
    payload = decode_access_token(token)
    assert payload["sub"] == registered.id


def test_login_returns_none_for_wrong_password():
    apply_all()
    client = get_db_client()
    service = UserService()
    email = f"user-{uuid.uuid4().hex}@example.com"
    service.register(client, email, "test-password")

    assert service.login(client, email, "wrong-password") is None


def test_get_current_user_returns_registered_user():
    apply_all()
    client = get_db_client()
    service = UserService()
    email = f"user-{uuid.uuid4().hex}@example.com"
    registered = service.register(client, email, "test-password")

    found = service.get_current_user(client, registered.id)

    assert found is not None
    assert found.email == email
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/app/auth/test_service.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.auth.service'`.

- [ ] **Step 3: Write minimal implementation**

`backend/app/auth/service.py`:
```python
from typing import Optional

from app.auth.helper import generate_id, hash_password, verify_password
from app.auth.repository import UserRepository
from app.auth.schema import UserSchema
from core.security import create_access_token


class UserService:
    def __init__(self) -> None:
        self._repo = UserRepository()

    def register(self, client, email: str, password: str) -> UserSchema:
        if self._repo.get_by_email(client, email) is not None:
            raise ValueError(f"Email already registered: {email}")
        user = UserSchema(
            id=generate_id(),
            email=email,
            password_hash=hash_password(password),
            created_by="system",
            updated_by="system",
        )
        return self._repo.insert(client, user)

    def login(self, client, email: str, password: str) -> Optional[str]:
        user = self._repo.get_by_email(client, email)
        if user is None or not verify_password(password, user.password_hash):
            return None
        return create_access_token({"sub": user.id, "email": user.email})

    def get_current_user(self, client, user_id: str) -> Optional[UserSchema]:
        return self._repo.get_by_id(client, user_id)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/app/auth/test_service.py -v`
Expected: 5 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/app/auth/service.py backend/tests/app/auth/test_service.py
git commit -m "feat(backend): add UserService (register, login, get_current_user)"
```

---

### Task 14: `api/v1/auth` routes + router registration

**Files:**
- Create: `backend/api/v1/auth/__init__.py` (empty)
- Create: `backend/api/v1/auth/request.py`
- Create: `backend/api/v1/auth/response.py`
- Create: `backend/api/v1/auth/routes.py`
- Modify: `backend/api/v1/router.py`
- Test: `backend/tests/api/auth/__init__.py` (empty), `backend/tests/api/auth/test_routes.py`

**Interfaces:**
- Consumes: `UserService` from Task 13; `ApiResponse`, `ok`, `created`, `bad_request`, `not_found` from `core.utils.api_status_mapping`; `get_db_client` from `core.db`; `decode_access_token` from `core.security`.
- Produces: `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `GET /api/v1/auth/me`. `me` depends on a new `get_current_user_id` FastAPI dependency (reads `Authorization: Bearer <token>`, returns the decoded `sub`) — this is what any future protected route in Phase 2+ reuses via `Depends(get_current_user_id)`.

- [ ] **Step 1: Write the failing test**

`backend/tests/api/auth/test_routes.py`:
```python
import uuid

from fastapi.testclient import TestClient

from main import app
from migrations.apply import apply_all

client = TestClient(app)


def test_register_returns_201_with_user():
    apply_all()
    email = f"user-{uuid.uuid4().hex}@example.com"

    response = client.post("/api/v1/auth/register", json={"email": email, "password": "test-password"})

    assert response.status_code == 201
    body = response.json()
    assert body["data"]["email"] == email
    assert "password" not in body["data"]


def test_register_rejects_duplicate_email():
    apply_all()
    email = f"user-{uuid.uuid4().hex}@example.com"
    client.post("/api/v1/auth/register", json={"email": email, "password": "test-password"})

    response = client.post("/api/v1/auth/register", json={"email": email, "password": "test-password"})

    assert response.status_code == 400


def test_login_then_me_round_trip():
    apply_all()
    email = f"user-{uuid.uuid4().hex}@example.com"
    client.post("/api/v1/auth/register", json={"email": email, "password": "test-password"})

    login_response = client.post("/api/v1/auth/login", json={"email": email, "password": "test-password"})
    assert login_response.status_code == 200
    token = login_response.json()["data"]["access_token"]

    me_response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert me_response.status_code == 200
    assert me_response.json()["data"]["email"] == email


def test_me_without_token_returns_400():
    response = client.get("/api/v1/auth/me")

    assert response.status_code in (400, 422)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/api/auth/test_routes.py -v`
Expected: FAIL — `test_register_returns_201_with_user` fails with 404 (route doesn't exist yet).

- [ ] **Step 3: Write minimal implementation**

`backend/api/v1/auth/request.py`:
```python
from pydantic import BaseModel


class RegisterRequest(BaseModel):
    email: str
    password: str

    model_config = {"from_attributes": True}


class LoginRequest(BaseModel):
    email: str
    password: str

    model_config = {"from_attributes": True}
```

`backend/api/v1/auth/response.py`:
```python
from pydantic import BaseModel


class UserResponse(BaseModel):
    id: str
    email: str

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"

    model_config = {"from_attributes": True}
```

`backend/api/v1/auth/routes.py`:
```python
from typing import Annotated

from fastapi import APIRouter, Depends, Header, status

from api.v1.auth.request import LoginRequest, RegisterRequest
from api.v1.auth.response import TokenResponse, UserResponse
from app.auth.service import UserService
from core.db import get_db_client
from core.security import decode_access_token
from core.utils.api_status_mapping import ApiResponse, bad_request, created, not_found, ok

router = APIRouter(tags=["Auth"])
_service = UserService()
DBClient = Annotated[object, Depends(get_db_client)]


def get_current_user_id(authorization: Annotated[str, Header()]) -> str:
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise bad_request("Missing or malformed Authorization header.")
    payload = decode_access_token(token)
    if payload is None:
        raise bad_request("Invalid or expired token.")
    return payload["sub"]


@router.post(
    "/register",
    response_model=ApiResponse[UserResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user",
    description="Creates a new user account with an email and password.",
)
def register(payload: RegisterRequest, client: DBClient):
    try:
        user = _service.register(client, payload.email, payload.password)
    except ValueError as exc:
        raise bad_request(str(exc))
    return created(UserResponse(id=user.id, email=user.email), message="User registered successfully.")


@router.post(
    "/login",
    response_model=ApiResponse[TokenResponse],
    summary="Log in",
    description="Verifies email and password, returns a JWT access token.",
)
def login(payload: LoginRequest, client: DBClient):
    token = _service.login(client, payload.email, payload.password)
    if token is None:
        raise bad_request("Invalid email or password.")
    return ok(TokenResponse(access_token=token), message="Login successful.")


@router.get(
    "/me",
    response_model=ApiResponse[UserResponse],
    summary="Get current user",
    description="Returns the authenticated user's profile, resolved from the bearer token.",
)
def me(client: DBClient, user_id: Annotated[str, Depends(get_current_user_id)]):
    user = _service.get_current_user(client, user_id)
    if user is None:
        raise not_found("User not found.")
    return ok(UserResponse(id=user.id, email=user.email), message="User retrieved successfully.")
```

Modify `backend/api/v1/router.py` — read its current content first, then add the auth router alongside health:
```python
from fastapi import APIRouter

from api.v1.auth.routes import router as auth_router
from api.v1.health.routes import router as health_router

api_router = APIRouter()
api_router.include_router(health_router, prefix="/health")
api_router.include_router(auth_router, prefix="/auth")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/api/auth/test_routes.py -v`
Expected: 4 passed.

- [ ] **Step 5: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: every test from Phase 0 plus Tasks 1–14 passes (cloud LLM tests `SKIPPED` unless you've added keys).

- [ ] **Step 6: Commit**

```bash
git add backend/api/v1/auth backend/api/v1/router.py backend/tests/api/auth
git commit -m "feat(backend): add auth routes (register/login/me) and wire into v1 router"
```

---

### Task 15: End-to-end verification

**Files:** none created — verification only.

- [ ] **Step 1: Run the full backend suite one more time from a clean state**

```bash
cd backend
python -m migrations.apply
pytest -v
```
Expected: all green (cloud LLM provider tests skip unless keys are set — that's expected, not a failure).

- [ ] **Step 2: Manually verify the register→login→me flow against a live server**

```bash
uvicorn main:app --reload
```
In another shell:
```bash
curl -X POST http://localhost:8000/api/v1/auth/register -H "Content-Type: application/json" -d "{\"email\":\"phase1-check@example.com\",\"password\":\"test-password\"}"
curl -X POST http://localhost:8000/api/v1/auth/login -H "Content-Type: application/json" -d "{\"email\":\"phase1-check@example.com\",\"password\":\"test-password\"}"
```
Copy the `access_token` from the login response, then:
```bash
curl http://localhost:8000/api/v1/auth/me -H "Authorization: Bearer <paste-token-here>"
```
Expected: the `me` response echoes back `phase1-check@example.com`. Stop the server after.

- [ ] **Step 3: Verify provider swap manually**

```bash
python -c "
from app.llm.registry import get_provider
from app.llm.base import ChatMessage
p = get_provider('ollama')
print(p.complete([ChatMessage(role='user', content='Reply with exactly one word: pong')]).text)
"
```
Expected: prints a response containing "pong" (or close to it — small local models aren't perfectly instruction-following, the point is a real completion came back). If you've added a cloud API key, repeat with `get_provider('openai')` etc. to confirm the swap really works end-to-end, not just in unit tests.

- [ ] **Step 4: Confirm no outstanding changes**

```bash
git status
```
If clean, Phase 1 is done. If not, stage and commit whatever remains with a message describing it.

---

## Self-Review Notes

- **Spec coverage:** revamp_shiruvox.md Phase 1's four bullets (`app/llm`, `app/vectorstore`, `app/ingestion`, `app/auth`) map to Tasks 2–7, 8, 9, and 10–14 respectively. The Verify line ("register a user, log in, get a JWT; swap LLM provider via config and get a successful completion from at least 2 providers; add + query a test doc's chunks in Chroma") maps to Task 14's route tests + Task 15's manual checks, Task 7's registry test + Task 6's live Ollama test (the "at least 2 providers" is satisfied by Ollama always + any cloud provider once a key is added — Phase 1 doesn't require a cloud key to be considered done, per the Global Constraints' local-first note), and Task 8/9's vectorstore tests.
- **Placeholder scan:** no TBD/TODO; every step has complete, runnable code.
- **Type/signature consistency:** `LLMProvider.complete(messages, model=None) -> CompletionResult` is identical across Tasks 2–7. `VectorStore.add`/`query`/`delete` signatures introduced in Task 8 are used identically in Task 9's integration test. `UserRepository`'s three methods (Task 12) are called with identical signatures in Task 13's service and nowhere else. `UserService`'s three methods (Task 13) are called identically in Task 14's routes.
- **Scope check:** no password reset, no email verification, no refresh tokens, no roles/permissions, no `soft_delete`/`update`/`get_all` on `UserRepository` — none of these are in this phase's spec, and adding them now would be scope creep the Global Constraints explicitly rule out.
- **Phantom-API check:** every third-party SDK call in this plan (OpenAI's `chat.completions.create`, Anthropic's `messages.create` with a separate `system` kwarg, Ollama's `Client.chat`/`embed`, Gemini's `genai.Client(api_key=...).models.generate_content`, Chroma's `PersistentClient`/`get_or_create_collection`/custom `EmbeddingFunction`) was verified against current library documentation before being written into this plan, not recalled from training-data memory — the exact failure mode module-architecture.md's Agentic Coding Standards calls "Phantom API Usage."
