# Session-Scoped LLM Provider (BYOK) + Hybrid Vision OCR Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let a user choose their LLM provider + optional API key per session (no storage, expires on logout), and fix image-only PDF ingestion by transcribing scanned pages with a hybrid OCR pipeline (self-hosted PaddleOCR-VL-1.6 when a GPU is available, session-provider vision LLM otherwise).

**Architecture:** Two optional request headers (`X-LLM-Provider`, `X-LLM-Api-Key`) carry the session's choice on every API call; a FastAPI dependency reads them and every LLM call site threads the override into `registry.get_provider()`, which now bypasses its cache when a caller supplies a key. OCR extends `_extract_pages` with an engine-selection step (GPU + reachable local service → PaddleOCR-VL container; otherwise → session-provider vision call).

**Tech Stack:** FastAPI, pydantic, httpx (already a dependency), React 19 + Vite, vitest, pytest, Docker + vLLM.

**Spec:** `docs/superpowers/specs/2026-09-18-llm-session-provider-and-ocr-design.md`

## Global Constraints

- Provider/API key live in `sessionStorage` only, client-side. Never `localStorage`, never a JWT claim, never persisted server-side, never logged.
- Embeddings always use `get_embedding_function()` (`backend/app/vectorstore/embedding.py`) — no task in this plan touches it.
- `get_provider()`'s cache is bypassed only when a caller-supplied API key is present; the no-key path must remain byte-for-byte today's behavior (existing tests in `tests/app/llm/test_registry.py` must keep passing unmodified).
- Ollama recommendation is advisory only — no auto-pull, no auto-select.
- The OCR transcription prompt is the fixed string in Task 9 — not user-configurable, identical across both OCR engines.
- PaddleOCR-VL (`backend/app/ocr/client.py`) never goes through `app/llm/registry.py`'s session-provider/BYOK resolution — it is a dedicated local OCR engine, not a general chat provider. Only the vision-LLM fallback path uses session-provider resolution.
- OCR engine choice is decided once per document at ingestion start, never re-decided mid-document.
- Voice (`app/voice/*`), PR review (`app/pr_review/*`), and dictation (`app/dictation/*`) call sites are explicitly OUT of scope for this plan — the spec names chat send, dual-learner, explanation/study generation, and OCR only. Do not touch those files.

---

## Task 1: Registry cache bypass for BYOK API keys

**Files:**

- Modify: `backend/app/llm/registry.py`
- Test: `backend/tests/app/llm/test_registry.py`

**Interfaces:**

- Produces: `get_provider(name: str, api_key: Optional[str] = None) -> LLMProvider` — identical behavior to today when `api_key` is omitted; when given, returns a fresh, uncached instance built with that key instead of the `.env`-configured one. Later tasks (2, 3, 4, 9, 10) call this with `api_key` threaded from the session override.

- [ ] **Step 1: Write the failing tests**

Add to `backend/tests/app/llm/test_registry.py`:

```python
def test_get_provider_with_api_key_bypasses_cache(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    from core.config import get_settings
    get_settings.cache_clear()

    first = get_provider("openai", api_key="sk-user-one")
    second = get_provider("openai", api_key="sk-user-two")

    assert isinstance(first, OpenAIProvider)
    assert first is not second


def test_get_provider_with_api_key_does_not_require_env_key(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    from core.config import get_settings
    get_settings.cache_clear()

    provider = get_provider("openai", api_key="sk-user-supplied")

    assert isinstance(provider, OpenAIProvider)


def test_get_provider_without_api_key_still_cached(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    from core.config import get_settings
    get_settings.cache_clear()

    first = get_provider("ollama")
    second = get_provider("ollama")

    assert first is second
```

- [ ] **Step 2: Run tests to verify the new ones fail**

Run: `cd backend && pytest tests/app/llm/test_registry.py -v`
Expected: the three new tests FAIL (`get_provider() takes 1 positional argument but 2 were given` or similar); the three pre-existing tests still PASS.

- [ ] **Step 3: Implement the cache bypass**

Replace `get_provider` in `backend/app/llm/registry.py` (lines 27-50) with:

```python
def get_provider(name: str, api_key: Optional[str] = None) -> LLMProvider:
    if api_key is not None:
        return _build_provider(name, api_key)

    if name in _instances:
        return _instances[name]

    provider = _build_provider(name, api_key=None)
    _instances[name] = provider
    return provider


def _build_provider(name: str, api_key: Optional[str]) -> LLMProvider:
    settings = get_settings()
    if name == "openai":
        key = api_key or settings.openai_api_key
        if not key:
            raise LLMError("OpenAI is not configured (OPENAI_API_KEY is missing).")
        return OpenAIProvider(api_key=key)
    elif name == "anthropic":
        key = api_key or settings.anthropic_api_key
        if not key:
            raise LLMError("Anthropic is not configured (ANTHROPIC_API_KEY is missing).")
        return AnthropicProvider(api_key=key)
    elif name == "gemini":
        key = api_key or settings.gemini_api_key
        if not key:
            raise LLMError("Gemini is not configured (GEMINI_API_KEY is missing).")
        return GeminiProvider(api_key=key)
    elif name == "ollama":
        return OllamaProvider(host=settings.ollama_host)
    else:
        raise ValueError(f"Unknown LLM provider: {name}")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && pytest tests/app/llm/test_registry.py -v`
Expected: all 6 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/llm/registry.py backend/tests/app/llm/test_registry.py
git commit -m "feat(llm): bypass provider cache when a caller supplies an API key"
```

---

## Task 2: Session LLM override dependency + wire into chat send / dual-learner

**Files:**

- Modify: `backend/core/security/dependencies.py`
- Modify: `backend/core/security/__init__.py`
- Modify: `backend/api/v1/chat/routes.py`
- Modify: `backend/app/chat/service.py`
- Modify: `backend/app/retrieval/service.py`
- Test: `backend/tests/core/test_security.py`
- Test: `backend/tests/api/chat/test_routes.py`

**Interfaces:**

- Consumes: `get_provider(name, api_key=None)` from Task 1.
- Produces: `get_session_llm_override(x_llm_provider: str | None = Header(None), x_llm_api_key: str | None = Header(None)) -> tuple[str | None, str | None]` in `core/security/dependencies.py`, re-exported from `core/security/__init__.py`. `ChatService.send_message(..., api_key: Optional[str] = None)`, `ChatService.dual_learner_turn(..., api_key: Optional[str] = None)`, `RetrievalService.hybrid_search(..., api_key: Optional[str] = None)` — later tasks (3) follow this identical `api_key: Optional[str] = None` parameter-threading pattern on their own services.

- [ ] **Step 1: Write the failing dependency test**

Add to `backend/tests/core/test_security.py`:

```python
from core.security.dependencies import get_session_llm_override


def test_get_session_llm_override_reads_headers_when_present():
    result = get_session_llm_override(x_llm_provider="anthropic", x_llm_api_key="sk-ant-123")
    assert result == ("anthropic", "sk-ant-123")


def test_get_session_llm_override_defaults_to_none():
    result = get_session_llm_override(x_llm_provider=None, x_llm_api_key=None)
    assert result == (None, None)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && pytest tests/core/test_security.py -v`
Expected: FAIL with `ImportError: cannot import name 'get_session_llm_override'`.

- [ ] **Step 3: Implement the dependency**

Add to `backend/core/security/dependencies.py` (after the existing imports, `Header` is already imported at line 3):

```python
def get_session_llm_override(
    x_llm_provider: Annotated[Optional[str], Header()] = None,
    x_llm_api_key: Annotated[Optional[str], Header()] = None,
) -> tuple[Optional[str], Optional[str]]:
    """Reads the session's optional provider/key override, sent by the frontend
    as headers on every request (see LlmSessionContext, Task 6). Never persisted;
    read fresh from the request each time. Returns (None, None) when the user
    hasn't chosen a session provider, which every call site treats as
    'fall through to today's behavior.'"""
    return x_llm_provider, x_llm_api_key
```

Update `backend/core/security/__init__.py`:

```python
from core.security.dependencies import get_current_user_id, get_session_llm_override
from core.security.jwt import create_access_token, decode_access_token

__all__ = ["create_access_token", "decode_access_token", "get_current_user_id", "get_session_llm_override"]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && pytest tests/core/test_security.py -v`
Expected: all PASS.

- [ ] **Step 5: Thread the override through chat send + dual-learner**

In `backend/app/retrieval/service.py`, change `hybrid_search`'s signature (line 33-43) to add `api_key: Optional[str] = None` and use it at the `get_provider` call (line 45):

```python
    def hybrid_search(
        self,
        client,
        source_type: str,
        source_id: str,
        query: str,
        n_results: int = 5,
        page_number: Optional[int] = None,
        page_window: Optional[int] = None,
        provider_name: Optional[str] = None,
        api_key: Optional[str] = None,
    ) -> list["RetrievalHit"]:
        provider_name = provider_name or get_settings().llm_default_provider
        hyde_provider = get_provider(provider_name, api_key=api_key)
```

In `backend/app/chat/service.py`, change `send_message`'s signature (lines 21-32) to add `api_key: Optional[str] = None`, pass it to `hybrid_search` (line 39-42) and to `get_provider` (line 63):

```python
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
        provider_name: Optional[str] = None,
        api_key: Optional[str] = None,
    ) -> Iterator[str]:
        provider_name = provider_name or get_settings().llm_default_provider
        conversation = self._conversations.get_or_create(client, user_id, source_type, source_id)
        self._messages.insert(
            client, MessageSchema(id=generate_id(), conversation_id=conversation.id, role="user", content=content)
        )

        hits = self._retrieval.hybrid_search(
            client, source_type, source_id, content, page_number=page_number, page_window=page_window,
            provider_name=provider_name, api_key=api_key,
        )
```

and:

```python
        provider = get_provider(provider_name, api_key=api_key)
        accumulated = []
```

Do the same for `_build_context_and_history` (lines 82-90) and `dual_learner_turn` (lines 92-117+) in the same file:

```python
    def _build_context_and_history(self, client, source_type, source_id, query, page_number, page_window, provider_name, api_key=None):
        hits = self._retrieval.hybrid_search(
            client, source_type, source_id, query, page_number=page_number, page_window=page_window,
            provider_name=provider_name, api_key=api_key,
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
        provider_name: Optional[str] = None,
        api_key: Optional[str] = None,
    ) -> Iterator[tuple[str, str]]:
        provider_name = provider_name or get_settings().llm_default_provider
        conversation = self._conversations.get_or_create(client, user_id, source_type, source_id)

        if user_message:
            self._messages.insert(
                client, MessageSchema(id=generate_id(), conversation_id=conversation.id, role="user", content=user_message)
            )

        query_text = user_message or "Continue the discussion."
        context_text, citations = self._build_context_and_history(
            client, source_type, source_id, query_text, page_number, page_window, provider_name, api_key,
        )
        provider = get_provider(provider_name, api_key=api_key)
```

(the rest of `dual_learner_turn`'s body, the `for persona_id in (persona_a, persona_b):` loop, is unchanged — it already uses the `provider` local variable built above.)

- [ ] **Step 6: Wire the dependency into the routes**

In `backend/api/v1/chat/routes.py`, add the import and dependency alias near the existing ones (after line 27, `CurrentUserId = ...`):

```python
from core.security import get_current_user_id, get_session_llm_override
# (replaces the existing `from core.security import get_current_user_id` line 17)

SessionLlm = Annotated[tuple[Optional[str], Optional[str]], Depends(get_session_llm_override)]
```

Update `send_message` (lines 62-73) and `dual_learner` (lines 81-92) to accept and use it:

```python
def send_message(source_type: SourceType, source_id: str, payload: SendMessageRequest, client: DBClient, user_id: CurrentUserId, session_llm: SessionLlm):
    _assert_owns_source(client, user_id, source_type, source_id)
    session_provider, session_api_key = session_llm
    provider_name = _resolve_provider(session_provider or payload.provider)

    def event_stream():
        for chunk in _service.send_message(
            client, user_id, source_type.value, source_id, payload.content,
            persona_id=payload.persona_id, page_number=payload.page_number, page_window=payload.page_window,
            provider_name=provider_name, api_key=session_api_key,
        ):
            yield chunk
    return StreamingResponse(event_stream(), media_type="text/event-stream")
```

```python
def dual_learner(source_type: SourceType, source_id: str, payload: DualLearnerRequest, client: DBClient, user_id: CurrentUserId, session_llm: SessionLlm):
    _assert_owns_source(client, user_id, source_type, source_id)
    session_provider, session_api_key = session_llm
    provider_name = _resolve_provider(session_provider or payload.provider)

    def event_stream():
        for persona_id, text_chunk in _service.dual_learner_turn(
            client, user_id, source_type.value, source_id, user_message=payload.user_message,
            page_number=payload.page_number, page_window=payload.page_window,
            provider_name=provider_name, api_key=session_api_key,
        ):
            yield f"data: {json.dumps({'persona': persona_id, 'delta': text_chunk})}\n\n"
    return StreamingResponse(event_stream(), media_type="text/event-stream")
```

This implements the spec's precedence rule: header override (`session_provider`) takes priority over the request body's `payload.provider`, which in turn falls through to `resolve_provider_name`'s `.env` default when both are `None`.

- [ ] **Step 7: Write the failing route-level test**

Add to `backend/tests/api/chat/test_routes.py` (reuse the file's existing `_auth_header`/`_seed_source` helpers):

```python
def test_send_message_with_session_header_overrides_body_provider(monkeypatch):
    monkeypatch.setenv("OLLAMA_API_KEY_UNUSED", "n/a")  # no-op, keeps monkeypatch import used if needed
    headers, user_id = _auth_header()
    source_id = _seed_source(user_id)

    captured = {}
    from app.llm.registry import get_provider as real_get_provider
    import app.chat.service as chat_service_module

    def fake_get_provider(name, api_key=None):
        captured["name"] = name
        captured["api_key"] = api_key
        return real_get_provider("ollama")

    monkeypatch.setattr(chat_service_module, "get_provider", fake_get_provider)

    response = client.post(
        f"/api/v1/chat/document/{source_id}/messages",
        headers={**headers, "X-LLM-Provider": "ollama", "X-LLM-Api-Key": "unused-for-ollama"},
        json={"content": "Where is the capital of France?", "provider": "openai"},
    )

    assert response.status_code == 200
    assert captured["name"] == "ollama"  # header override won, not the body's "openai"
```

- [ ] **Step 8: Run the test suite**

Run: `cd backend && pytest tests/core/test_security.py tests/api/chat/test_routes.py tests/app/llm/test_registry.py -v`
Expected: all PASS. (Requires local Postgres per this repo's existing test setup — same as every other `tests/api/*` test.)

- [ ] **Step 9: Commit**

```bash
git add backend/core/security/dependencies.py backend/core/security/__init__.py backend/api/v1/chat/routes.py backend/app/chat/service.py backend/app/retrieval/service.py backend/tests/core/test_security.py backend/tests/api/chat/test_routes.py
git commit -m "feat(chat): honor X-LLM-Provider/X-LLM-Api-Key session override on send/dual-learner"
```

---

## Task 3: Wire session override into study explanation + video-block explanation

**Files:**

- Modify: `backend/api/v1/study/routes.py`
- Modify: `backend/app/study/service.py`
- Modify: `backend/api/v1/youtube/routes.py`
- Modify: `backend/app/youtube/service.py`
- Test: `backend/tests/app/study/test_service.py`

**Interfaces:**

- Consumes: `get_session_llm_override` (Task 2), `get_provider(name, api_key=None)` (Task 1).
- Produces: `StudyService.get_or_generate(..., api_key: Optional[str] = None)`, `YoutubeService.generate_video_blocks(..., api_key: Optional[str] = None)` — no other task depends on these signatures.

- [ ] **Step 1: Write the failing test**

Add to `backend/tests/app/study/test_service.py` (read the file first to match its existing fixture/setup style before appending):

```python
def test_get_or_generate_threads_api_key_to_provider(monkeypatch):
    import app.study.service as study_service_module

    captured = {}

    def fake_get_provider(name, api_key=None):
        captured["api_key"] = api_key
        class _FakeCompletion:
            text = "EXPLANATION:\nx\nKEY_TERMS:\ny"
        class _FakeProvider:
            def complete(self, messages, model=None):
                return _FakeCompletion()
        return _FakeProvider()

    monkeypatch.setattr(study_service_module, "get_provider", fake_get_provider)
    # (follow this file's existing pattern for seeding a document_id/page_number
    # with a real chunk row via ChunkRepository/DocumentRepository — copy the
    # setup already used by this file's other get_or_generate tests)
```

Note for the implementer: this file already has working tests for `get_or_generate` with real seeded chunks — copy that exact seeding pattern rather than inventing a new one, then call `service.get_or_generate(client, document_id, page_number, api_key="sk-test-123")` and assert `captured["api_key"] == "sk-test-123"`.

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && pytest tests/app/study/test_service.py -v -k api_key`
Expected: FAIL with `TypeError: get_or_generate() got an unexpected keyword argument 'api_key'`.

- [ ] **Step 3: Implement**

In `backend/app/study/service.py`, update `get_or_generate` (lines 30-54):

```python
    def get_or_generate(
        self, client, document_id: str, page_number: int, provider_name: Optional[str] = None,
        api_key: Optional[str] = None,
    ) -> Optional[PageSummarySchema]:
        cached = self._summaries.get(client, document_id, page_number)
        if cached is not None:
            return cached

        _, rows = client.fetch(
            "SELECT id FROM public.shiruvox_chunks WHERE source_type='document' AND source_id=%s AND page_number=%s AND deleted_at IS NULL",
            [document_id, page_number],
        )
        if not rows:
            return None
        chunks = self._chunks.get_by_ids(client, [rows[0][0]])
        page_text = chunks[0].text

        provider_name = provider_name or get_settings().llm_default_provider
        provider = get_provider(provider_name, api_key=api_key)
```

In `backend/api/v1/study/routes.py`, add the session dependency and pass it through:

```python
from typing import Annotated, Optional

from fastapi import APIRouter, Depends

from api.v1.study.response import PageSummaryResponse
from app.documents.repository import DocumentRepository
from app.study.service import StudyService
from core.db import get_db_client
from core.security import get_current_user_id, get_session_llm_override
from core.utils.api_status_mapping import ApiResponse, not_found, ok

router = APIRouter(tags=["Study"])
_service = StudyService()
_documents = DocumentRepository()
DBClient = Annotated[object, Depends(get_db_client)]
CurrentUserId = Annotated[str, Depends(get_current_user_id)]
SessionLlm = Annotated[tuple[Optional[str], Optional[str]], Depends(get_session_llm_override)]


@router.get(
    "/{document_id}/pages/{page_number}",
    response_model=ApiResponse[PageSummaryResponse],
    summary="Get a page's AI explanation and key terms",
    description="Returns the cached explanation/key-terms for a document page, generating and caching it on first request.",
)
def get_page_summary(document_id: str, page_number: int, client: DBClient, user_id: CurrentUserId, session_llm: SessionLlm):
    doc = _documents.get_by_id(client, document_id)
    if doc is None or doc.user_id != user_id:
        raise not_found("Page not found for this document.")
    session_provider, session_api_key = session_llm
    summary = _service.get_or_generate(client, document_id, page_number, provider_name=session_provider, api_key=session_api_key)
    if summary is None:
        raise not_found("Page not found for this document.")
    return ok(
        PageSummaryResponse(document_id=summary.document_id, page_number=summary.page_number,
                             explanation=summary.explanation, key_terms=summary.key_terms),
        message="Page summary retrieved.",
    )
```

In `backend/app/youtube/service.py`, update `generate_video_blocks` (lines 155-171) the same way: add `api_key: Optional[str] = None` to the signature and pass it to `get_provider(provider_name, api_key=api_key)` at line 171.

In `backend/api/v1/youtube/routes.py`, add the `SessionLlm` dependency import (same pattern as Task 3's `study/routes.py` edit above — `from core.security import get_current_user_id, get_session_llm_override` and `SessionLlm = Annotated[tuple[Optional[str], Optional[str]], Depends(get_session_llm_override)]` near this file's existing `CurrentUserId` alias), then update `get_video_blocks` (lines 100-104):

```python
def get_video_blocks(video_row_id: str, client: DBClient, user_id: CurrentUserId, session_llm: SessionLlm):
    video = _videos.get_by_id(client, video_row_id)
    if video is None or video.user_id != user_id:
        raise not_found("Video not found.")
    session_provider, session_api_key = session_llm
    blocks = _service.generate_video_blocks(client, user_id, video_row_id, provider_name=session_provider, api_key=session_api_key)
```

(the rest of the function, building `VideoBlocksResponse`, is unchanged.)

- [ ] **Step 4: Run tests**

Run: `cd backend && pytest tests/app/study/test_service.py -v`
Expected: all PASS, including the new test.

- [ ] **Step 5: Commit**

```bash
git add backend/api/v1/study/routes.py backend/app/study/service.py backend/api/v1/youtube/routes.py backend/app/youtube/service.py backend/tests/app/study/test_service.py
git commit -m "feat(study): honor session LLM override on page/video-block explanation"
```

---

## Task 4: Ollama hardware recommendation endpoint

**Files:**

- Create: `backend/app/system/__init__.py`
- Create: `backend/app/system/gpu.py`
- Create: `backend/api/v1/system/__init__.py`
- Create: `backend/api/v1/system/routes.py`
- Create: `backend/api/v1/system/response.py`
- Modify: `backend/api/v1/router.py`
- Test: `backend/tests/app/system/test_gpu.py`
- Test: `backend/tests/api/system/test_routes.py`

**Interfaces:**

- Produces: `detect_gpu_vram_mb() -> Optional[int]` and `recommend_ollama_model(vram_mb: Optional[int]) -> str` in `app/system/gpu.py`. Task 10 (OCR engine selection) reuses `detect_gpu_vram_mb()` — do not duplicate the `nvidia-smi` subprocess call there.

- [ ] **Step 1: Write the failing unit tests**

Create `backend/tests/app/system/__init__.py` (empty) and `backend/tests/app/system/test_gpu.py`:

```python
from app.system.gpu import recommend_ollama_model


def test_recommend_ollama_model_high_vram():
    assert recommend_ollama_model(24_576) == "qwen2.5:32b"


def test_recommend_ollama_model_mid_vram():
    assert recommend_ollama_model(12_288) == "qwen2.5:14b"


def test_recommend_ollama_model_low_vram():
    assert recommend_ollama_model(8_192) == "phi4-mini:3.8b"


def test_recommend_ollama_model_no_gpu():
    assert recommend_ollama_model(None) == "phi4-mini:3.8b"


def test_recommend_ollama_model_below_all_tiers():
    assert recommend_ollama_model(4_096) == "phi4-mini:3.8b"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && pytest tests/app/system/test_gpu.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.system'`.

- [ ] **Step 3: Implement `app/system/gpu.py`**

Create `backend/app/system/__init__.py` (empty file).

Create `backend/app/system/gpu.py`:

```python
import subprocess
from typing import Optional


def detect_gpu_vram_mb() -> Optional[int]:
    """Returns the first NVIDIA GPU's total VRAM in MB, or None if no GPU is
    present / nvidia-smi isn't installed / the call fails for any reason.
    Never raises — callers treat None as 'no GPU, use the CPU/no-GPU path.'"""
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5, check=True,
        )
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return None
    first_line = result.stdout.strip().splitlines()[0] if result.stdout.strip() else ""
    try:
        return int(first_line.strip())
    except ValueError:
        return None


def recommend_ollama_model(vram_mb: Optional[int]) -> str:
    """Static VRAM->model table per the design spec. Advisory only -- callers
    must never auto-pull or auto-select based on this; it is shown to the user
    as a suggestion chip."""
    if vram_mb is not None and vram_mb >= 24_576:
        return "qwen2.5:32b"
    if vram_mb is not None and vram_mb >= 12_288:
        return "qwen2.5:14b"
    return "phi4-mini:3.8b"
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && pytest tests/app/system/test_gpu.py -v`
Expected: all PASS.

- [ ] **Step 5: Write the failing route test**

Create `backend/tests/api/system/__init__.py` (empty) and `backend/tests/api/system/test_routes.py`:

```python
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
        db, UserSchema(id=uuid.uuid4().hex[:32], email=f"sys-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    )
    token = create_access_token({"sub": user.id, "email": user.email})
    return {"Authorization": f"Bearer {token}"}


def test_ollama_recommendation_returns_a_model_name():
    headers = _auth_header()
    response = client.get("/api/v1/system/ollama-recommendation", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["data"]["model"] in {"qwen2.5:32b", "qwen2.5:14b", "phi4-mini:3.8b"}
```

- [ ] **Step 6: Run test to verify it fails**

Run: `cd backend && pytest tests/api/system/test_routes.py -v`
Expected: FAIL with a 404 (route doesn't exist yet).

- [ ] **Step 7: Implement the route**

Create `backend/api/v1/system/__init__.py` (empty file).

Create `backend/api/v1/system/response.py`:

```python
from pydantic import BaseModel


class OllamaRecommendationResponse(BaseModel):
    model: str
    vram_mb: int | None
```

Create `backend/api/v1/system/routes.py`:

```python
from typing import Annotated

from fastapi import APIRouter, Depends

from api.v1.system.response import OllamaRecommendationResponse
from app.system.gpu import detect_gpu_vram_mb, recommend_ollama_model
from core.security import get_current_user_id
from core.utils.api_status_mapping import ApiResponse, ok

router = APIRouter(tags=["System"])
CurrentUserId = Annotated[str, Depends(get_current_user_id)]


@router.get(
    "/ollama-recommendation",
    response_model=ApiResponse[OllamaRecommendationResponse],
    summary="Recommend an Ollama model for this machine",
    description="Advisory only -- checks GPU VRAM via nvidia-smi and suggests a local model tier. Never auto-pulls or auto-selects.",
)
def get_ollama_recommendation(user_id: CurrentUserId):
    vram_mb = detect_gpu_vram_mb()
    model = recommend_ollama_model(vram_mb)
    return ok(OllamaRecommendationResponse(model=model, vram_mb=vram_mb), message="Recommendation computed.")
```

Update `backend/api/v1/router.py` — add the import (after line 13, alphabetically before `voice_router`):

```python
from api.v1.system.routes import router as system_router
```

and the registration (after line 27, `audio_router`):

```python
api_router.include_router(system_router, prefix="/system")
```

- [ ] **Step 8: Run tests**

Run: `cd backend && pytest tests/app/system/test_gpu.py tests/api/system/test_routes.py -v`
Expected: all PASS. (This machine has an NVIDIA GPU per this session's `nvidia-smi` check, so the route test exercises the real detection path, not just the None branch.)

- [ ] **Step 9: Commit**

```bash
git add backend/app/system backend/api/v1/system backend/api/v1/router.py backend/tests/app/system backend/tests/api/system
git commit -m "feat(system): add advisory Ollama model recommendation endpoint"
```

---

## Task 5: Vision input support in `ChatMessage` and provider `complete()`

**Files:**

- Modify: `backend/app/llm/base.py`
- Modify: `backend/app/llm/openai_provider.py`
- Modify: `backend/app/llm/anthropic_provider.py`
- Modify: `backend/app/llm/gemini_provider.py`
- Modify: `backend/app/llm/ollama_provider.py`
- Test: `backend/tests/app/llm/test_openai_provider.py` (create if it doesn't already exist — check first)
- Test: `backend/tests/app/llm/test_ollama_provider.py` (create if it doesn't already exist — check first)

**Interfaces:**

- Produces: `ChatMessage(role: str, content: str, image: Optional[bytes] = None)`, `NotSupportedError(LLMError)` in `app/llm/base.py`. Task 11 (documents/service.py OCR fallback) constructs `ChatMessage(role="user", content=PROMPT, image=png_bytes)` and calls `.complete()`.

- [ ] **Step 1: Check for existing provider test files**

Run: `cd backend && ls tests/app/llm/`
If `test_openai_provider.py` or `test_ollama_provider.py` already exist, read them first and match their existing mocking style instead of the pattern below.

- [ ] **Step 2: Write the failing tests**

Create/append to `backend/tests/app/llm/test_openai_provider.py`:

```python
from unittest.mock import MagicMock, patch

from app.llm.base import ChatMessage
from app.llm.openai_provider import OpenAIProvider


def test_complete_with_image_sends_vision_content_block():
    with patch("app.llm.openai_provider.OpenAI") as mock_openai_cls:
        mock_client = MagicMock()
        mock_openai_cls.return_value = mock_client
        mock_client.chat.completions.create.return_value.choices = [
            MagicMock(message=MagicMock(content="transcribed text"))
        ]
        from core.config import get_settings
        import os
        os.environ.setdefault("DATABASE_URL", "postgresql://u:p@localhost:5432/shiruvox")
        os.environ.setdefault("JWT_SECRET", "test-secret")
        get_settings.cache_clear()

        provider = OpenAIProvider(api_key="sk-fake")
        result = provider.complete([ChatMessage(role="user", content="OCR this", image=b"\x89PNG\r\n")])

        assert result.text == "transcribed text"
        sent_messages = mock_client.chat.completions.create.call_args.kwargs["messages"]
        content_block = sent_messages[0]["content"]
        assert isinstance(content_block, list)
        assert content_block[1]["type"] == "image_url"
        assert content_block[1]["image_url"]["url"].startswith("data:image/png;base64,")
```

Create `backend/tests/app/llm/test_ollama_provider.py`:

```python
import pytest

from app.llm.base import ChatMessage, NotSupportedError
from app.llm.ollama_provider import OllamaProvider


def test_complete_with_image_raises_not_supported():
    provider = OllamaProvider(host="http://localhost:11434")
    with pytest.raises(NotSupportedError):
        provider.complete([ChatMessage(role="user", content="OCR this", image=b"\x89PNG\r\n")])
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `cd backend && pytest tests/app/llm/test_openai_provider.py tests/app/llm/test_ollama_provider.py -v`
Expected: FAIL — `ChatMessage() got an unexpected keyword argument 'image'` and `ImportError: cannot import name 'NotSupportedError'`.

- [ ] **Step 4: Implement**

In `backend/app/llm/base.py`, update the `ChatMessage` dataclass (lines 10-13) and add `NotSupportedError` (after `LLMError`, line 7):

```python
class LLMError(Exception):
    """Raised for any LLM provider failure — missing config, SDK error, or empty completion."""


class NotSupportedError(LLMError):
    """Raised when a provider is asked to do something it structurally cannot,
    e.g. an image-input call against a provider with no vision support."""


@dataclass
class ChatMessage:
    role: str
    content: str
    image: Optional[bytes] = None
```

In `backend/app/llm/openai_provider.py`, replace the message-building in both `complete` (line 22) and `stream` (line 35) with a shared helper. Add near the top of the class:

```python
    @staticmethod
    def _to_openai_messages(messages: list[ChatMessage]) -> list[dict]:
        import base64
        result = []
        for m in messages:
            if m.image is None:
                result.append({"role": m.role, "content": m.content})
            else:
                encoded = base64.b64encode(m.image).decode("ascii")
                result.append({
                    "role": m.role,
                    "content": [
                        {"type": "text", "text": m.content},
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{encoded}"}},
                    ],
                })
        return result
```

Replace `messages=[{"role": m.role, "content": m.content} for m in messages]` at both call sites (lines 22 and 35) with `messages=self._to_openai_messages(messages)`.

In `backend/app/llm/anthropic_provider.py`, apply the same pattern — Anthropic's vision format is `{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": <b64>}}` alongside a `{"type": "text", "text": ...}` block. Add:

```python
    @staticmethod
    def _to_anthropic_content(message: "ChatMessage"):
        import base64
        if message.image is None:
            return message.content
        encoded = base64.b64encode(message.image).decode("ascii")
        return [
            {"type": "text", "text": message.content},
            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": encoded}},
        ]
```

Replace `turns = [{"role": m.role, "content": m.content} for m in messages if m.role != "system"]` (lines 20 and 36) with `turns = [{"role": m.role, "content": self._to_anthropic_content(m)} for m in messages if m.role != "system"]`.

In `backend/app/llm/gemini_provider.py`, Gemini's `generate_content` accepts a `contents` list mixing strings and `types.Part`/inline-data objects. Replace the `prompt = "\n\n".join(...)` line (lines 19 and 29) with a helper that builds a list instead of a joined string when any message carries an image:

```python
    @staticmethod
    def _to_gemini_contents(messages: list["ChatMessage"]):
        from google.genai import types
        parts = []
        for m in messages:
            parts.append(f"{m.role}: {m.content}")
            if m.image is not None:
                parts.append(types.Part.from_bytes(data=m.image, mime_type="image/png"))
        return parts
```

Replace `prompt = "\n\n".join(f"{m.role}: {m.content}" for m in messages)` at both call sites with `prompt = self._to_gemini_contents(messages)` (the variable name stays `prompt`, its type changes from `str` to `list`, which `generate_content(contents=prompt)` already accepts).

In `backend/app/llm/ollama_provider.py`, add a guard at the top of both `complete` (line 17) and `stream` (line 29):

```python
    def complete(self, messages: list[ChatMessage], model: Optional[str] = None) -> CompletionResult:
        if any(m.image is not None for m in messages):
            raise NotSupportedError("Ollama provider does not support image input in this app.")
        chosen_model = model or self.default_model
```

(same guard at the top of `stream`), and update the import line (line 6) to include `NotSupportedError`:

```python
from app.llm.base import ChatMessage, CompletionResult, LLMError, LLMProvider, NotSupportedError, _ensure_stream_yielded, _ensure_text
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd backend && pytest tests/app/llm/ -v`
Expected: all PASS, including every pre-existing provider test (the `image=None` default keeps all non-image call sites byte-for-byte unchanged).

- [ ] **Step 6: Commit**

```bash
git add backend/app/llm/base.py backend/app/llm/openai_provider.py backend/app/llm/anthropic_provider.py backend/app/llm/gemini_provider.py backend/app/llm/ollama_provider.py backend/tests/app/llm/test_openai_provider.py backend/tests/app/llm/test_ollama_provider.py
git commit -m "feat(llm): add optional image input to ChatMessage and vision-capable providers"
```

---

## Task 6: PaddleOCR-VL client + hybrid engine selection

**Files:**

- Create: `backend/app/ocr/__init__.py`
- Create: `backend/app/ocr/client.py`
- Create: `backend/app/ocr/selection.py`
- Test: `backend/tests/app/ocr/test_selection.py`
- Test: `backend/tests/app/ocr/test_client.py`
- Modify: `backend/core/config/settings.py`
- Modify: `backend/pyproject.toml`

**Interfaces:**

- Consumes: `detect_gpu_vram_mb()` from Task 4 (`app/system/gpu.py`).
- Produces: `PaddleOcrClient.transcribe_pages(page_images: list[bytes]) -> list[str]` in `app/ocr/client.py` (raises `OcrServiceError` on any failure — network, timeout, non-2xx). `select_ocr_engine() -> Literal["paddleocr_vl", "vision_llm"]` in `app/ocr/selection.py`. Task 7 (documents/service.py) calls both.

- [ ] **Step 1: Add settings**

In `backend/core/config/settings.py`, add after `voice_frame_ms` (line 52):

```python
    ocr_service_url: str = Field(default="http://localhost:8100", validation_alias="SHIRUVOX_OCR_SERVICE_URL")
    ocr_service_timeout_s: int = 120
```

- [ ] **Step 2: Write the failing selection test**

Create `backend/tests/app/ocr/__init__.py` (empty) and `backend/tests/app/ocr/test_selection.py`:

```python
from unittest.mock import patch

from app.ocr.selection import select_ocr_engine


def test_selects_paddleocr_vl_when_gpu_and_service_reachable():
    with patch("app.ocr.selection.detect_gpu_vram_mb", return_value=8192), \
         patch("app.ocr.selection._is_ocr_service_reachable", return_value=True):
        assert select_ocr_engine() == "paddleocr_vl"


def test_falls_back_to_vision_llm_when_no_gpu():
    with patch("app.ocr.selection.detect_gpu_vram_mb", return_value=None):
        assert select_ocr_engine() == "vision_llm"


def test_falls_back_to_vision_llm_when_gpu_but_service_unreachable():
    with patch("app.ocr.selection.detect_gpu_vram_mb", return_value=8192), \
         patch("app.ocr.selection._is_ocr_service_reachable", return_value=False):
        assert select_ocr_engine() == "vision_llm"
```

- [ ] **Step 3: Run test to verify it fails**

Run: `cd backend && pytest tests/app/ocr/test_selection.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.ocr'`.

- [ ] **Step 4: Implement `app/ocr/selection.py`**

Create `backend/app/ocr/__init__.py` (empty file).

Create `backend/app/ocr/selection.py`:

```python
from typing import Literal

import httpx

from app.system.gpu import detect_gpu_vram_mb
from core.config import get_settings


def _is_ocr_service_reachable() -> bool:
    try:
        response = httpx.get(f"{get_settings().ocr_service_url}/v1/models", timeout=2.0)
        return response.status_code == 200
    except httpx.HTTPError:
        return False


def select_ocr_engine() -> Literal["paddleocr_vl", "vision_llm"]:
    """Decided once per document at ingestion start (see documents/service.py's
    _process_and_index). GPU present and the local vLLM container reachable ->
    self-hosted PaddleOCR-VL; otherwise -> the session-provider vision LLM
    fallback. Never re-checked mid-document."""
    if detect_gpu_vram_mb() is None:
        return "vision_llm"
    if not _is_ocr_service_reachable():
        return "vision_llm"
    return "paddleocr_vl"
```

- [ ] **Step 5: Run test to verify it passes**

Run: `cd backend && pytest tests/app/ocr/test_selection.py -v`
Expected: all PASS.

- [ ] **Step 6: Write the failing client test**

Create `backend/tests/app/ocr/test_client.py`:

```python
import respx
import httpx

from app.ocr.client import PaddleOcrClient, OcrServiceError

OCR_PROMPT = (
    "Transcribe this document page completely and exactly as written. Include "
    "all text, mathematical notation (using LaTeX where applicable), and "
    "pseudocode. Describe diagrams and figures in [brackets] at the point they "
    "appear. Ignore watermarks. Output only the transcription, no commentary."
)


@respx.mock
def test_transcribe_pages_sends_one_multi_image_request():
    route = respx.post("http://localhost:8100/v1/chat/completions").mock(
        return_value=httpx.Response(200, json={
            "choices": [{"message": {"content": "<page>page one text<page>page two text"}}]
        })
    )
    client = PaddleOcrClient(base_url="http://localhost:8100")

    result = client.transcribe_pages([b"page1-png-bytes", b"page2-png-bytes"])

    assert route.called
    request_body = route.calls[0].request.content
    assert b"data:image/png;base64" in request_body
    assert isinstance(result, str)
    assert "page one text" in result


@respx.mock
def test_transcribe_pages_raises_on_failure():
    respx.post("http://localhost:8100/v1/chat/completions").mock(
        return_value=httpx.Response(500, json={"error": "server error"})
    )
    client = PaddleOcrClient(base_url="http://localhost:8100")

    try:
        client.transcribe_pages([b"page1-png-bytes"])
        assert False, "expected OcrServiceError"
    except OcrServiceError:
        pass
```

Note for the implementer: if `respx` is not already a dev dependency, add `"respx>=0.21"` to `backend/pyproject.toml`'s `[project.optional-dependencies].dev` list and run `pip install -e ".[dev]"` (or this repo's equivalent install command — check `backend/pyproject.toml`'s existing dev extras for the exact install flow) before running this test.

- [ ] **Step 7: Run test to verify it fails**

Run: `cd backend && pytest tests/app/ocr/test_client.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.ocr.client'`.

- [ ] **Step 8: Implement `app/ocr/client.py`**

```python
import base64

import httpx

from core.config import get_settings

_OCR_PROMPT = (
    "Transcribe this document page completely and exactly as written. Include "
    "all text, mathematical notation (using LaTeX where applicable), and "
    "pseudocode. Describe diagrams and figures in [brackets] at the point they "
    "appear. Ignore watermarks. Output only the transcription, no commentary."
)


class OcrServiceError(Exception):
    """Raised when the self-hosted PaddleOCR-VL service call fails for any
    reason (network, timeout, non-2xx response)."""


class PaddleOcrClient:
    """Thin OpenAI-compatible HTTP client for the self-hosted PaddleOCR-VL-1.6
    vLLM container (see docker-compose.ocr.yml, Task 8). Deliberately
    independent of app.llm.registry -- this is a dedicated OCR engine, not a
    general chat provider, and never goes through session-provider/BYOK
    resolution."""

    def __init__(self, base_url: str | None = None) -> None:
        self._base_url = base_url or get_settings().ocr_service_url
        self._timeout = get_settings().ocr_service_timeout_s

    def transcribe_pages(self, page_images: list[bytes]) -> str:
        """Sends every page as one multi-image chat-completions call (not one
        call per page), matching PaddleOCR-VL's batch design and bounding
        request-count latency on longer documents."""
        content = [{"type": "text", "text": _OCR_PROMPT}]
        for image_bytes in page_images:
            encoded = base64.b64encode(image_bytes).decode("ascii")
            content.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{encoded}"}})

        try:
            response = httpx.post(
                f"{self._base_url}/v1/chat/completions",
                json={
                    "model": "PaddlePaddle/PaddleOCR-VL-1.6",
                    "messages": [{"role": "user", "content": content}],
                    "temperature": 0.0,
                },
                timeout=self._timeout,
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise OcrServiceError(f"PaddleOCR-VL request failed: {exc}") from exc

        body = response.json()
        try:
            return body["choices"][0]["message"]["content"]
        except (KeyError, IndexError) as exc:
            raise OcrServiceError("PaddleOCR-VL returned an unexpected response shape.") from exc
```

- [ ] **Step 9: Run tests to verify they pass**

Run: `cd backend && pytest tests/app/ocr/ -v`
Expected: all PASS.

- [ ] **Step 10: Commit**

```bash
git add backend/app/ocr backend/tests/app/ocr backend/core/config/settings.py backend/pyproject.toml
git commit -m "feat(ocr): add PaddleOCR-VL client and hybrid engine selection"
```

---

## Task 7: Wire hybrid OCR into document ingestion

**Files:**

- Modify: `backend/app/documents/service.py`
- Modify: `backend/api/v1/documents/routes.py`
- Test: `backend/tests/app/documents/test_service.py` (check if it exists first; if not, check `backend/tests/api/documents/test_routes.py` for the closest existing pattern)

**Interfaces:**

- Consumes: `select_ocr_engine()`, `PaddleOcrClient` (Task 6), `get_provider(name, api_key=None)` (Task 1), `ChatMessage(..., image=...)` / `NotSupportedError` (Task 5), `get_session_llm_override` (Task 2).

- [ ] **Step 1: Check for an existing service-level test file**

Run: `cd backend && ls tests/app/documents/ 2>/dev/null || echo "none"`
If `test_service.py` exists, read it fully first and match its fixture/mocking conventions instead of the pattern below.

- [ ] **Step 2: Write the failing tests**

Create (or append to) `backend/tests/app/documents/test_service.py`:

```python
from unittest.mock import MagicMock, patch

import pymupdf

from app.documents.service import DocumentService
from core.db import get_db_client
from migrations.apply import apply_all


def _image_only_pdf_bytes() -> bytes:
    """A PDF with a rendered image on the page but no extractable text layer --
    the exact shape that fails today (see docs/superpowers/specs/2026-09-18-
    llm-session-provider-and-ocr-design.md's diagnosis of the real failing PDF)."""
    doc = pymupdf.open()
    page = doc.new_page()
    # Insert a tiny blank raster image with no text layer.
    pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 10, 10))
    pixmap.set_rect(pixmap.irect, (255, 255, 255))
    page.insert_image(page.rect, pixmap=pixmap)
    return doc.tobytes()


def test_image_only_pdf_triggers_ocr_and_ingests_successfully():
    apply_all()
    client = get_db_client()
    service = DocumentService()

    with patch("app.documents.service.select_ocr_engine", return_value="paddleocr_vl"), \
         patch("app.documents.service.PaddleOcrClient") as mock_client_cls:
        mock_client_cls.return_value.transcribe_pages.return_value = "Transcribed page text."

        document = service.ingest_pdf(client, "user-1", "scanned.pdf", _image_only_pdf_bytes())

    assert document.status == "ready"
    assert document.page_count == 1


def test_image_only_pdf_falls_back_to_vision_llm_and_ingests():
    apply_all()
    client = get_db_client()
    service = DocumentService()

    with patch("app.documents.service.select_ocr_engine", return_value="vision_llm"), \
         patch("app.documents.service.get_provider") as mock_get_provider:
        mock_provider = MagicMock()
        mock_provider.complete.return_value.text = "Transcribed via vision LLM."
        mock_get_provider.return_value = mock_provider

        document = service.ingest_pdf(client, "user-1", "scanned.pdf", _image_only_pdf_bytes())

    assert document.status == "ready"


def test_image_only_pdf_stays_failed_if_ocr_call_fails():
    apply_all()
    client = get_db_client()
    service = DocumentService()

    with patch("app.documents.service.select_ocr_engine", return_value="paddleocr_vl"), \
         patch("app.documents.service.PaddleOcrClient") as mock_client_cls:
        mock_client_cls.return_value.transcribe_pages.side_effect = Exception("service down")

        document = service.ingest_pdf(client, "user-1", "scanned.pdf", _image_only_pdf_bytes())

    assert document.status == "failed"
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `cd backend && pytest tests/app/documents/test_service.py -v -k ocr`
Expected: FAIL (current `_extract_pages` returns no pages for this PDF, so `_process_and_index` marks it `"failed"` unconditionally — see the existing `if not pages:` branch at `documents/service.py:110-114`).

- [ ] **Step 4: Implement**

In `backend/app/documents/service.py`, add imports (after line 12):

```python
from app.llm.base import ChatMessage
from app.llm.registry import get_provider
from app.ocr.client import OcrServiceError, PaddleOcrClient
from app.ocr.selection import select_ocr_engine
```

(`get_settings` is already imported in this file at line 11 as `from core.config.settings import get_settings` — reuse that existing import, don't add a second one.)

Replace `_extract_pages` (lines 169-177) to accept an optional OCR context and fall back per-page:

```python
    def _extract_pages(
        self, pdf_bytes: bytes, api_key: Optional[str] = None,
    ) -> tuple[list[tuple[int, str]], int]:
        pages = []
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
            total_page_count = doc.page_count
            text_pages: list[tuple[int, str]] = []
            image_only_page_numbers: list[int] = []
            page_images: dict[int, bytes] = {}
            for page_number, page in enumerate(doc, start=1):
                text = page.get_text().strip()
                if text:
                    text_pages.append((page_number, text))
                else:
                    image_only_page_numbers.append(page_number)
                    page_images[page_number] = page.get_pixmap(dpi=150).tobytes("png")

            if image_only_page_numbers:
                ocr_texts = self._transcribe_image_only_pages(
                    [page_images[n] for n in image_only_page_numbers], api_key=api_key,
                )
                for page_number, ocr_text in zip(image_only_page_numbers, ocr_texts):
                    if ocr_text:
                        text_pages.append((page_number, ocr_text))

            pages = sorted(text_pages, key=lambda p: p[0])
        return pages, total_page_count

    def _transcribe_image_only_pages(self, page_images: list[bytes], api_key: Optional[str]) -> list[str]:
        """Returns one transcription string per input image, in the same order.
        A page whose transcription fails contributes an empty string (that page
        stays untextable, matching today's per-page tolerance) rather than
        failing the whole document."""
        engine = select_ocr_engine()
        if engine == "paddleocr_vl":
            try:
                combined = PaddleOcrClient().transcribe_pages(page_images)
                # PaddleOCR-VL's multi-image response is one combined transcription;
                # this app stores per-page text, so split is not attempted here --
                # store the combined text against the first image-only page and
                # leave the rest empty rather than guess at a split boundary.
                return [combined] + [""] * (len(page_images) - 1)
            except OcrServiceError:
                return [""] * len(page_images)

        # vision_llm fallback: one call per page (Ollama route intentionally
        # excluded -- NotSupportedError there means the page stays empty).
        settings = get_settings()
        provider_name = settings.llm_default_provider
        results = []
        for image_bytes in page_images:
            try:
                provider = get_provider(provider_name, api_key=api_key)
                completion = provider.complete(
                    [ChatMessage(role="user", content=_OCR_PROMPT, image=image_bytes)]
                )
                results.append(completion.text)
            except Exception:
                results.append("")
        return results
```

Add the shared prompt constant near the top of the file (after the imports, before `class DocumentStorageMissingError`):

```python
_OCR_PROMPT = (
    "Transcribe this document page completely and exactly as written. Include "
    "all text, mathematical notation (using LaTeX where applicable), and "
    "pseudocode. Describe diagrams and figures in [brackets] at the point they "
    "appear. Ignore watermarks. Output only the transcription, no commentary."
)
```

Update `_process_and_index` (line 105) and its two callers (`ingest_pdf` line 52, `refresh_document` line 76) to accept and thread an optional `api_key`:

```python
    def ingest_pdf(self, client, user_id: str, filename: str, pdf_bytes: bytes, api_key: Optional[str] = None) -> DocumentSchema:
```

(update the `_process_and_index` call at the end of `ingest_pdf`, line 52, to `return self._process_and_index(client, document, pdf_bytes, api_key=api_key)`)

```python
    def refresh_document(self, client, user_id: str, document_id: str, api_key: Optional[str] = None) -> DocumentSchema:
```

(same update to its `_process_and_index` call at line 76)

```python
    def _process_and_index(self, client, document: DocumentSchema, pdf_bytes: bytes, api_key: Optional[str] = None) -> DocumentSchema:
        try:
            pages, total_page_count = self._extract_pages(pdf_bytes, api_key=api_key)
```

In `backend/api/v1/documents/routes.py`, add the `SessionLlm` dependency (same pattern as Task 3) to `upload` and `refresh_document`:

```python
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, UploadFile

from api.v1.documents.request import AssignTagRequest
from api.v1.documents.response import DocumentResponse, DocumentTagsResponse
from app.documents.repository import DocumentRepository, TagRepository
from app.documents.service import DocumentService, DocumentStorageMissingError
from core.db import get_db_client
from core.security import get_current_user_id, get_session_llm_override
from core.utils.api_status_mapping import ApiResponse, bad_request, created, no_content, not_found, ok

router = APIRouter(tags=["Documents"])
_service = DocumentService()
_documents = DocumentRepository()
_tags = TagRepository()
DBClient = Annotated[object, Depends(get_db_client)]
CurrentUserId = Annotated[str, Depends(get_current_user_id)]
SessionLlm = Annotated[tuple[Optional[str], Optional[str]], Depends(get_session_llm_override)]
```

```python
def upload(file: UploadFile, client: DBClient, user_id: CurrentUserId, session_llm: SessionLlm):
    pdf_bytes = file.file.read()
    _, session_api_key = session_llm
    document = _service.ingest_pdf(client, user_id, file.filename, pdf_bytes, api_key=session_api_key)
    message = "Document uploaded, but processing failed." if document.status == "failed" else "Document uploaded."
    return created(_to_response(document), message=message)
```

```python
def refresh_document(document_id: str, client: DBClient, user_id: CurrentUserId, session_llm: SessionLlm):
    doc = _documents.get_by_id(client, document_id)
    if doc is None or doc.user_id != user_id:
        raise not_found("Document not found.")
    _, session_api_key = session_llm
    try:
        document = _service.refresh_document(client, user_id, document_id, api_key=session_api_key)
    except DocumentStorageMissingError as exc:
        raise bad_request(str(exc))
    message = "Document refreshed, but processing failed." if document.status == "failed" else "Document refreshed."
    return ok(_to_response(document), message=message)
```

Note: the session's chosen *provider name* (not just the key) matters for the vision-LLM fallback too — but `_process_and_index`/`_extract_pages` only receives `api_key` above, using `settings.llm_default_provider` unconditionally for the fallback engine. This is an intentional simplification consistent with the spec's OCR section, which does not require the fallback to honor a session-chosen *provider name* — only the session *key* for whichever provider ends up used matters for the "except embedding, applies to all tasks" BYOK requirement. If a reviewer flags this as a gap against the spec's broader "session provider governs all tasks" framing, the fix is to also thread `session_provider` into `_extract_pages`/`_transcribe_image_only_pages` exactly like `api_key` — note it in the ledger as a ruling either way, don't silently pick one.

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd backend && pytest tests/app/documents/test_service.py -v`
Expected: all PASS, including every pre-existing test in this file (born-digital PDFs never call `_transcribe_image_only_pages` since `image_only_page_numbers` stays empty for them).

- [ ] **Step 6: Run the full existing document test suite for regressions**

Run: `cd backend && pytest tests/app/documents/ tests/api/documents/ -v`
Expected: all PASS, including `test_upload_with_unparseable_pdf_returns_failed_status_and_message` (a truly corrupt, non-PDF byte string still fails at the `pymupdf.open()` call inside `_extract_pages`'s `try` in `_process_and_index`, before OCR is ever attempted).

- [ ] **Step 7: Commit**

```bash
git add backend/app/documents/service.py backend/api/v1/documents/routes.py backend/tests/app/documents/test_service.py
git commit -m "feat(documents): OCR image-only PDF pages via hybrid PaddleOCR-VL/vision-LLM engine"
```

---

## Task 8: `docker-compose.ocr.yml`

**Files:**

- Create: `docker-compose.ocr.yml` (repo root)
- Modify: `README.md`

**Interfaces:** None (infra only; Task 6/7's code already points at `http://localhost:8100` by default via `ocr_service_url`).

- [ ] **Step 1: Create the compose file**

Create `docker-compose.ocr.yml` at the repo root, mirroring the header style and GPU-reservation block of the existing `docker-compose.voice.yml`:

```yaml
# docker-compose.ocr.yml (repo root)
# Self-hosted PaddleOCR-VL-1.6 for image-only PDF transcription (primary OCR
# engine per docs/superpowers/specs/2026-09-18-llm-session-provider-and-ocr-design.md).
# Falls back to the session-provider vision LLM when this isn't running or no
# GPU is available -- this container is optional, not required to run the app.
#   docker compose -f docker-compose.ocr.yml up
services:
  ocr:
    image: vllm/vllm-openai:latest
    ports:
      - "8100:8100"
    command:
      - --model
      - PaddlePaddle/PaddleOCR-VL-1.6
      - --trust-remote-code
      - --max-num-batched-tokens
      - "16384"
      - --no-enable-prefix-caching
      - --mm-processor-cache-gb
      - "0"
      - --port
      - "8100"
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]
```

- [ ] **Step 2: Update the README**

In `README.md`'s "Voice (parked)" section area, add a new section after it (before "## Repo layout"):

```markdown
## OCR (optional)

Image-only PDFs (scanned pages with no text layer) are transcribed by a self-hosted PaddleOCR-VL-1.6 container when a GPU is available, falling back to your session's chosen LLM provider's vision input otherwise. Requires an NVIDIA GPU + nvidia-docker; skip this entirely and the fallback path covers it.

```

docker compose -f docker-compose.ocr.yml up

```

```

- [ ] **Step 3: Verify the compose file parses**

Run: `docker compose -f docker-compose.ocr.yml config`
Expected: prints the resolved config with no errors (does not require actually starting the container or having the image pulled).

- [ ] **Step 4: Commit**

```bash
git add docker-compose.ocr.yml README.md
git commit -m "feat(ocr): add docker-compose service for self-hosted PaddleOCR-VL-1.6"
```

---

## Task 9: Frontend `LlmSessionContext` + `apiFetch` header wiring + logout clearing

**Files:**

- Create: `frontend/src/llm/LlmSessionContext.tsx`
- Modify: `frontend/src/lib/api.ts`
- Modify: `frontend/src/auth/AuthContext.tsx`
- Modify: `frontend/src/App.tsx` (wrap the app in the new provider)
- Test: `frontend/src/__tests__/LlmSessionContext.test.tsx`

**Interfaces:**

- Produces: `LLM_PROVIDER_KEY = "shiruvox_llm_provider"`, `LLM_API_KEY_KEY = "shiruvox_llm_key"` exported constants; `LlmSessionProvider`, `useLlmSession(): { provider: string | null; apiKey: string | null; setSession: (provider: string | null, apiKey: string | null) => void; clearSession: () => void }` from `frontend/src/llm/LlmSessionContext.tsx`. Tasks 10 and 11 import `useLlmSession` and the two exported key constants.

- [ ] **Step 1: Write the failing test**

Create `frontend/src/__tests__/LlmSessionContext.test.tsx`:

```tsx
import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { LLM_API_KEY_KEY, LLM_PROVIDER_KEY, LlmSessionProvider, useLlmSession } from "../llm/LlmSessionContext";

afterEach(() => {
  sessionStorage.clear();
});

describe("useLlmSession", () => {
  it("starts empty when sessionStorage has nothing set", () => {
    const { result } = renderHook(() => useLlmSession(), { wrapper: LlmSessionProvider });
    expect(result.current.provider).toBeNull();
    expect(result.current.apiKey).toBeNull();
  });

  it("setSession writes to sessionStorage and updates state", () => {
    const { result } = renderHook(() => useLlmSession(), { wrapper: LlmSessionProvider });

    act(() => {
      result.current.setSession("anthropic", "sk-ant-test");
    });

    expect(result.current.provider).toBe("anthropic");
    expect(result.current.apiKey).toBe("sk-ant-test");
    expect(sessionStorage.getItem(LLM_PROVIDER_KEY)).toBe("anthropic");
    expect(sessionStorage.getItem(LLM_API_KEY_KEY)).toBe("sk-ant-test");
  });

  it("clearSession removes both sessionStorage keys", () => {
    const { result } = renderHook(() => useLlmSession(), { wrapper: LlmSessionProvider });
    act(() => {
      result.current.setSession("openai", "sk-test");
    });

    act(() => {
      result.current.clearSession();
    });

    expect(result.current.provider).toBeNull();
    expect(sessionStorage.getItem(LLM_PROVIDER_KEY)).toBeNull();
    expect(sessionStorage.getItem(LLM_API_KEY_KEY)).toBeNull();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/__tests__/LlmSessionContext.test.tsx`
Expected: FAIL — module doesn't exist yet.

- [ ] **Step 3: Implement `LlmSessionContext.tsx`**

Create `frontend/src/llm/LlmSessionContext.tsx`:

```tsx
import { createContext, useCallback, useContext, useState, type ReactNode } from "react";

export const LLM_PROVIDER_KEY = "shiruvox_llm_provider";
export const LLM_API_KEY_KEY = "shiruvox_llm_key";

type LlmSessionValue = {
  provider: string | null;
  apiKey: string | null;
  setSession: (provider: string | null, apiKey: string | null) => void;
  clearSession: () => void;
};

const LlmSessionContext = createContext<LlmSessionValue | undefined>(undefined);

export function LlmSessionProvider({ children }: { children: ReactNode }) {
  const [provider, setProvider] = useState<string | null>(() => sessionStorage.getItem(LLM_PROVIDER_KEY));
  const [apiKey, setApiKey] = useState<string | null>(() => sessionStorage.getItem(LLM_API_KEY_KEY));

  const setSession = useCallback((newProvider: string | null, newApiKey: string | null) => {
    if (newProvider) sessionStorage.setItem(LLM_PROVIDER_KEY, newProvider);
    else sessionStorage.removeItem(LLM_PROVIDER_KEY);

    if (newApiKey) sessionStorage.setItem(LLM_API_KEY_KEY, newApiKey);
    else sessionStorage.removeItem(LLM_API_KEY_KEY);

    setProvider(newProvider);
    setApiKey(newApiKey);
  }, []);

  const clearSession = useCallback(() => {
    sessionStorage.removeItem(LLM_PROVIDER_KEY);
    sessionStorage.removeItem(LLM_API_KEY_KEY);
    setProvider(null);
    setApiKey(null);
  }, []);

  return (
    <LlmSessionContext.Provider value={{ provider, apiKey, setSession, clearSession }}>
      {children}
    </LlmSessionContext.Provider>
  );
}

export function useLlmSession(): LlmSessionValue {
  const ctx = useContext(LlmSessionContext);
  if (!ctx) {
    throw new Error("useLlmSession must be used within an LlmSessionProvider");
  }
  return ctx;
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd frontend && npx vitest run src/__tests__/LlmSessionContext.test.tsx`
Expected: all PASS.

- [ ] **Step 5: Wire headers into `apiFetch` and clear on logout**

In `frontend/src/lib/api.ts`, update `authHeaders` (lines 18-21):

```typescript
import { LLM_API_KEY_KEY, LLM_PROVIDER_KEY } from "../llm/LlmSessionContext";

function authHeaders(): Record<string, string> {
  const token = localStorage.getItem(TOKEN_KEY);
  const headers: Record<string, string> = token ? { Authorization: `Bearer ${token}` } : {};

  const sessionProvider = sessionStorage.getItem(LLM_PROVIDER_KEY);
  const sessionApiKey = sessionStorage.getItem(LLM_API_KEY_KEY);
  if (sessionProvider) headers["X-LLM-Provider"] = sessionProvider;
  if (sessionApiKey) headers["X-LLM-Api-Key"] = sessionApiKey;

  return headers;
}
```

(the `import { LLM_API_KEY_KEY, LLM_PROVIDER_KEY }` line goes at the top of the file, after the existing `export const TOKEN_KEY` line to avoid a circular-import-looking placement — put it as the first import line instead, before line 1's constant, since `api.ts` currently has no imports at all.)

In `frontend/src/auth/AuthContext.tsx`, update `logout` (lines 21-24):

```tsx
import { LLM_API_KEY_KEY, LLM_PROVIDER_KEY, TOKEN_KEY } from "../lib/api";

// ...

  function logout() {
    localStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(LLM_PROVIDER_KEY);
    sessionStorage.removeItem(LLM_API_KEY_KEY);
    setToken(null);
  }
```

Wait — `LLM_PROVIDER_KEY`/`LLM_API_KEY_KEY` are exported from `llm/LlmSessionContext.tsx`, not `lib/api.ts`. Fix the import in `AuthContext.tsx` to pull from the correct module:

```tsx
import { TOKEN_KEY } from "../lib/api";
import { LLM_API_KEY_KEY, LLM_PROVIDER_KEY } from "../llm/LlmSessionContext";
```

- [ ] **Step 6: Wrap the app in `LlmSessionProvider`**

In `frontend/src/App.tsx`, add the import (after line 3's `import { AuthProvider } from "./auth/AuthContext";`):

```tsx
import { LlmSessionProvider } from "./llm/LlmSessionContext";
```

Nest it just inside `<AuthProvider>` (line 21) and close it just before `</AuthProvider>` (line 82) — neither provider reads from the other, so nesting order doesn't matter functionally, but this keeps every route's `<Routes>` block (lines 22-81) as the single child needing indentation changes:

```tsx
          <AuthProvider>
            <LlmSessionProvider>
              <Routes>
                {/* ...all existing <Route> children, lines 23-80, unchanged... */}
              </Routes>
            </LlmSessionProvider>
          </AuthProvider>
```

(Add matching indentation to the existing `<Route>` block's contents — a pure whitespace change, no route logic changes.)

- [ ] **Step 7: Add a failing-then-passing test for the logout clearing**

Check `frontend/src/__tests__/` for an existing `AuthContext.test.tsx`; if none exists, add this to `LlmSessionContext.test.tsx`:

```tsx
import { renderHook, act as authAct } from "@testing-library/react";
import { AuthProvider, useAuth } from "../auth/AuthContext";
import { LLM_PROVIDER_KEY as _LLM_PROVIDER_KEY } from "../llm/LlmSessionContext";

describe("AuthContext logout", () => {
  it("clears session LLM keys on logout", () => {
    sessionStorage.setItem(_LLM_PROVIDER_KEY, "openai");
    const { result } = renderHook(() => useAuth(), { wrapper: AuthProvider });

    authAct(() => {
      result.current.logout();
    });

    expect(sessionStorage.getItem(_LLM_PROVIDER_KEY)).toBeNull();
  });
});
```

- [ ] **Step 8: Run the full frontend test suite**

Run: `cd frontend && npm test`
Expected: all PASS, including every pre-existing test (no other test touches `authHeaders` behavior in a way that would break from the added optional headers).

- [ ] **Step 9: Commit**

```bash
git add frontend/src/llm frontend/src/lib/api.ts frontend/src/auth/AuthContext.tsx frontend/src/App.tsx frontend/src/__tests__/LlmSessionContext.test.tsx
git commit -m "feat(llm): add session-scoped provider/key context, wired into apiFetch and logout"
```

---

## Task 10: Login screen provider/key picker + Ollama recommendation chip

**Files:**

- Create: `frontend/src/llm/LlmProviderPicker.tsx`
- Modify: `frontend/src/pages/Login.tsx`
- Modify: `frontend/src/lib/api.ts` (add `getOllamaRecommendation`)
- Test: `frontend/src/__tests__/LlmProviderPicker.test.tsx`

**Interfaces:**

- Consumes: `useLlmSession` (Task 9).
- Produces: `LlmProviderPicker` component (props: none — reads/writes `useLlmSession()` directly) from `frontend/src/llm/LlmProviderPicker.tsx`. Task 11 reuses this exact component in the sidebar.

- [ ] **Step 1: Add the API function**

In `frontend/src/lib/api.ts`, add near the bottom (after `globalSearch`):

```typescript
// ---------------------------------------------------------------------------
// System
// ---------------------------------------------------------------------------

export type OllamaRecommendation = { model: string; vram_mb: number | null };

export function getOllamaRecommendation() {
  return apiFetch<ApiResponse<OllamaRecommendation>>("/system/ollama-recommendation");
}
```

- [ ] **Step 2: Write the failing component test**

Create `frontend/src/__tests__/LlmProviderPicker.test.tsx`:

```tsx
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { LlmProviderPicker } from "../llm/LlmProviderPicker";
import { LlmSessionProvider } from "../llm/LlmSessionContext";
import * as api from "../lib/api";

afterEach(() => {
  sessionStorage.clear();
  vi.restoreAllMocks();
});

describe("LlmProviderPicker", () => {
  it("is skippable -- renders with no provider selected by default", () => {
    render(<LlmProviderPicker />, { wrapper: LlmSessionProvider });
    expect(screen.getByRole("combobox")).toHaveValue("");
  });

  it("selecting a provider and typing a key updates the session", () => {
    render(<LlmProviderPicker />, { wrapper: LlmSessionProvider });

    fireEvent.change(screen.getByRole("combobox"), { target: { value: "anthropic" } });
    fireEvent.change(screen.getByPlaceholderText(/api key/i), { target: { value: "sk-ant-test" } });

    expect(sessionStorage.getItem("shiruvox_llm_provider")).toBe("anthropic");
    expect(sessionStorage.getItem("shiruvox_llm_key")).toBe("sk-ant-test");
  });

  it("shows the Ollama recommendation chip when Ollama is selected", async () => {
    vi.spyOn(api, "getOllamaRecommendation").mockResolvedValue({
      success: true, message: "ok", data: { model: "phi4-mini:3.8b", vram_mb: 8192 },
    });

    render(<LlmProviderPicker />, { wrapper: LlmSessionProvider });
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "ollama" } });

    await waitFor(() => expect(screen.getByText(/phi4-mini:3.8b/)).toBeInTheDocument());
  });
});
```

- [ ] **Step 3: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/__tests__/LlmProviderPicker.test.tsx`
Expected: FAIL — module doesn't exist yet.

- [ ] **Step 4: Implement `LlmProviderPicker.tsx`**

```tsx
import { useEffect, useState } from "react";

import { getOllamaRecommendation } from "../lib/api";
import { useLlmSession } from "./LlmSessionContext";

export function LlmProviderPicker() {
  const { provider, apiKey, setSession } = useLlmSession();
  const [recommendation, setRecommendation] = useState<string | null>(null);

  useEffect(() => {
    if (provider !== "ollama") {
      setRecommendation(null);
      return;
    }
    let cancelled = false;
    getOllamaRecommendation()
      .then((res) => {
        if (!cancelled) setRecommendation(res.data.model);
      })
      .catch(() => {
        if (!cancelled) setRecommendation(null);
      });
    return () => {
      cancelled = true;
    };
  }, [provider]);

  return (
    <div className="flex flex-col gap-2">
      <select
        value={provider ?? ""}
        onChange={(e) => setSession(e.target.value || null, apiKey)}
        className="rounded-md border border-line px-2 py-1 text-sm"
      >
        <option value="">Use server default</option>
        <option value="openai">OpenAI</option>
        <option value="anthropic">Anthropic</option>
        <option value="gemini">Gemini</option>
        <option value="ollama">Ollama</option>
      </select>
      {provider && provider !== "ollama" && (
        <input
          type="password"
          placeholder="API key (optional)"
          value={apiKey ?? ""}
          onChange={(e) => setSession(provider, e.target.value || null)}
          className="rounded-md border border-line px-2 py-1 text-sm"
        />
      )}
      {provider === "ollama" && recommendation && (
        <p className="text-xs text-ink-faint">Suggested for your machine: {recommendation}</p>
      )}
    </div>
  );
}
```

- [ ] **Step 5: Run test to verify it passes**

Run: `cd frontend && npx vitest run src/__tests__/LlmProviderPicker.test.tsx`
Expected: all PASS.

- [ ] **Step 6: Add the picker to the login screen**

In `frontend/src/pages/Login.tsx`, import and render it inside the form, skippable (no `required` attribute, form submits fine with it untouched). Add the import at the top:

```tsx
import { LlmProviderPicker } from "../llm/LlmProviderPicker";
```

Add it inside the `<form>` (after the password `<div>` block, lines 60-73, before the `{error && ...}` line 75):

```tsx
          <div>
            <p className="mb-1 block text-sm font-medium text-ink-dim">LLM provider (optional)</p>
            <LlmProviderPicker />
          </div>
```

- [ ] **Step 7: Run the full frontend test suite**

Run: `cd frontend && npm test`
Expected: all PASS.

- [ ] **Step 8: Commit**

```bash
git add frontend/src/llm/LlmProviderPicker.tsx frontend/src/pages/Login.tsx frontend/src/lib/api.ts frontend/src/__tests__/LlmProviderPicker.test.tsx
git commit -m "feat(llm): add skippable provider/key picker with Ollama recommendation to login"
```

---

## Task 11: Sidebar switcher + ChatPanel session pre-fill

**Files:**

- Modify: `frontend/src/components/Layout.tsx`
- Modify: `frontend/src/components/ChatPanel.tsx`

**Interfaces:**

- Consumes: `LlmProviderPicker` (Task 10), `useLlmSession` (Task 9).

- [ ] **Step 1: Add the switcher to the sidebar**

In `frontend/src/components/Layout.tsx`, import and render `LlmProviderPicker` next to `ThemeToggle` (line 50):

```tsx
import { LlmProviderPicker } from "../llm/LlmProviderPicker";
```

```tsx
        <div className="mt-4 flex flex-col gap-2 px-1">
          <LlmProviderPicker />
          <ThemeToggle />
        </div>
```

(replacing the existing `<div className="mt-4 flex items-center justify-between px-1"><ThemeToggle /></div>` at lines 49-51 — `flex items-center justify-between` was sized for one child; switch to `flex-col gap-2` now that there are two.)

- [ ] **Step 2: Pre-fill ChatPanel's provider dropdown from the session default**

In `frontend/src/components/ChatPanel.tsx`, import `useLlmSession` and change the initial state (line 63):

```tsx
import { useLlmSession } from "../llm/LlmSessionContext";
```

```tsx
  const { provider: sessionProvider } = useLlmSession();
  const [provider, setProvider] = useState<string>(sessionProvider ?? "openai");
```

This only changes the initial value ChatPanel's own dropdown starts at — per the spec, "the existing per-endpoint provider dropdown in ChatPanel keeps working unchanged; the session default just becomes what pre-fills it." The user can still change ChatPanel's dropdown independently afterward; that per-message choice still flows through `payload.provider` exactly as today, with the header override (Task 2) taking precedence server-side only when the user hasn't touched ChatPanel's dropdown away from... actually the header always wins per Task 2's `_resolve_provider(session_provider or payload.provider)`. Leave a one-line comment above the `useState` line noting this:

```tsx
  // NOTE: the session's X-LLM-Provider header (set via the sidebar switcher)
  // always wins server-side regardless of what this dropdown is changed to
  // (see api/v1/chat/routes.py's _resolve_provider precedence) -- this local
  // state only controls what the dropdown displays and what's sent as the
  // per-message fallback when no session provider is set.
```

- [ ] **Step 3: Manual verification (no automated test for this task — pure UI wiring already covered by Tasks 9/10's tests)**

Run: `cd frontend && npm run dev`
Visit `/login`, select a provider, confirm it appears pre-selected in the sidebar switcher after logging in, and that `ChatPanel`'s own dropdown starts on that same value when opening a document/video workspace.

- [ ] **Step 4: Run the full frontend test suite for regressions**

Run: `cd frontend && npm test`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/Layout.tsx frontend/src/components/ChatPanel.tsx
git commit -m "feat(llm): add sidebar provider switcher, pre-fill ChatPanel from session default"
```

---

## Task 12: Final regression pass

**Files:** none (verification only)

- [ ] **Step 1: Full backend suite**

Run: `cd backend && pytest -v`
Expected: all tests pass, including every test from Tasks 1-7 and every pre-existing test in the suite (registry, chat, study, youtube, documents, ollama/openai/anthropic/gemini providers).

- [ ] **Step 2: Full frontend suite**

Run: `cd frontend && npm run build && npm test`
Expected: build succeeds, all tests pass.

- [ ] **Step 3: Manual end-to-end pass**

Run backend (`uvicorn main:app --reload`) and frontend (`npm run dev`). Without any GPU/OCR container running:

- Register/login without picking a provider — confirm chat still works via the server's default provider (today's behavior, unchanged).
- Login again in a new session, pick`OpenAI ` + a real key(`OPENAI_API_KEY`)) in the login picker, send a chat message, confirm it responds (proves the header override reaches the backend and `get_provider` builds a working OpenAI client from it -- use .env file).
- Change the provider via the sidebar switcher mid-session, send another message, confirm the new provider is used.
- Log out — reopen devtools' Application/Storage tab, confirm both `shiruvox_llm_provider` and `shiruvox_llm_key` are gone from sessionStorage.
- Select "Ollama" in the picker, confirm the recommendation chip shows a real model name matching this machine's GPU tier (`phi4-mini:3.8b` for the 8GB RTX 4060 this was developed against).

If GPU + `docker compose -f docker-compose.ocr.yml up` are available: upload the real image-only PDF used to diagnose this feature (`E:\Mtech\SEM2\DRL\4. Temporal Difference Methods_cropped.pdf`, referenced in the spec) and confirm it now ingests with `status: "ready"` instead of `"failed"`, with readable chunk text visible in the document's Study/Chat context. Without the OCR container running, upload the same PDF with a session provider+key set that supports vision input (OpenAI/Anthropic/Gemini) and confirm the vision-LLM fallback path also successfully ingests it.

- [ ] **Step 4: No commit for this task** — it's verification only. If any step surfaces a miss, fix it in the relevant earlier task's file (small follow-up commit, e.g. `fix(llm): correct header precedence in chat routes`), then re-run Steps 1-3.
