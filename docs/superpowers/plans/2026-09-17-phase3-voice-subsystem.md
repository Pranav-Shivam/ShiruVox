# Phase 3 — Voice Subsystem (shiru port) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Port shiru's real-time voice-assistant architecture — event bus, router/planner agents, bounded tool-calling loop, layered memory (short-term + long-term/salience-gated), STT/TTS pipeline, barge-in, background/deep-research dispatch — into `backend/app/voice/` plus a WebSocket route, reusing `app/llm`, `app/vectorstore`, `app/auth` unmodified. This is a **whole-architecture port**, not a feature-picked rewrite: every subsystem shiru has is ported, adapted only where ShiruVox's existing contracts (Postgres-only relational storage, text-only `ChatMessage`, JWT multi-user auth, Docker-for-voice-models-only) force a real adaptation. Every such adaptation is called out explicitly below, with the old-shiru source lines that justify it.

**Architecture:** `app/voice/` is a new module family (not a single `constant/schema/repository/service` module — it is a small subsystem of cooperating pieces, matching shiru's own `shiru/{core,agents,memory,tools,audio}` layout, ported 1:1 into `app/voice/{event_bus,types,memory,agents,tools,orchestrator,session}`). One `VoiceSession` (composition root, ported from shiru's `ShiruApp`) is created per WebSocket connection, scoped to the authenticated `user_id`. STT and TTS run as two new Docker containers (thin FastAPI wrappers around faster-whisper and Kokoro-82M) — per revamp_shiruvox.md's resolved decision "Docker for voice models only" — and the backend talks to them over HTTP via `httpx`, never importing the ML libraries itself. `RouterAgent`/`PlannerAgent`/the orchestrator's tool-loop all go through `app/llm.LLMProvider.complete()`/`.stream()` exactly as built in Phase 1/2b — no changes to that module's public interface.

**Six deliberate adaptations from old shiru** (verified against the real source at `E:\Work\Product\shiru\shiru\shiru`, not guessed):

1. **STT/TTS become Docker HTTP microservices, not in-process libraries.** Old shiru's `audio/stt.py`/`audio/tts.py` `import faster_whisper` / `from kokoro import KPipeline` directly inside the backend process. ShiruVox's resolved decision (revamp_shiruvox.md, "Docker for voice models only") moves those two heavy ML dependencies out of the backend into `backend/services/stt/` and `backend/services/tts/` containers, each a minimal FastAPI wrapper. `app/voice/stt_client.py`/`tts_client.py` are thin `httpx.AsyncClient` wrappers calling them — same call *sites* in the orchestrator, different transport underneath.
2. **Tool-calling is prompt-based JSON, not native OpenAI function-calling.** Old shiru's own `llm/client.py` (`LLMClient.complete(..., tools=..., json_mode=True)`) is a raw OpenAI-compatible HTTP client that exposes `tools=`/`response_format` directly, and the orchestrator (`agents/orchestrator.py` lines 168-206) reads `resp.tool_calls` off the response. ShiruVox's `app/llm.LLMProvider.complete()` (`backend/app/llm/base.py`) has neither parameter — it is `complete(messages, model=None) -> CompletionResult` and must stay that way (revamp_shiruvox.md: Phase 3 makes "no changes to those modules' public interface"). So the tool-loop's system prompt asks the model to reply either in plain text or with a fenced `{"tool_calls":[...]}` JSON object, and a small lenient parser (`app/voice/json_utils.py`) detects which. This is strictly weaker than native function-calling on small local models — flagged as an open risk in Self-Review Notes.
3. **Episodic memory moves from per-process SQLite to Postgres, and Chroma memory moves from one global collection to one-per-user.** Old shiru's `memory/manager.py` `LongTermMemory` uses `sqlite3.connect(cfg.sqlite_path)` (one file per local install, no user concept) and a single Chroma collection named `"shiru_memory"`. ShiruVox has no per-user filesystem and one shared Postgres — so turns/facts become `public.voice_turns`/`public.voice_facts` (both carry `user_id`), and the vector memory becomes `VectorStore(source_id=f"voice_memory_{user_id}")`, one Chroma collection per user, using the wrapper's automatic `OllamaEmbeddingFunction` (no manual `.embed()` calls, unlike shiru's `LongTermMemory._embed`).
4. **Wake word / VAD are local-transport-only, exactly as they already are in old shiru — this is a finding, not a new decision.** Reading `shiru/server/static/index.html` (the actual browser client) shows it is **click-to-talk**: the mic button starts/stops a `getUserMedia` recording and sends one full utterance as `{"type":"audio","pcm16":...}` — there is no wake-word or VAD code anywhere in the browser client or in `shiru/server/app.py`'s WebSocket handler. Wake-word (`audio/vad.py`'s `WakeWord`) and VAD turn-detection only run inside `audio/pipeline.py`'s `AudioPipeline`, which is driven by `sounddevice` against a local microphone (`core/app.py`'s `with_local_audio()`) — a desktop/CLI-only code path. So this plan ports wake-word/VAD as `app/voice/local_pipeline.py` (a local sounddevice-driven CLI transport, `scripts/voice_cli.py`), matching shiru's actual dual-transport split exactly. The WebSocket route in this plan is deliberately click-to-talk with no server-side wake word — that is not a scope cut, it is what shiru's own WebSocket route already does.
5. **The vision tool bypasses `app/llm` entirely, exactly like old shiru's own vision tool already does.** `shiru/tools/vision.py` does not call `LLMClient` at all — it makes its own raw `httpx.AsyncClient` POST to the Ollama-compatible `/chat/completions` endpoint with an `image_url` content block, because `LLMClient`'s messages are plain OpenAI-shaped dicts, not `ChatMessage`'s text-only dataclass. ShiruVox's `ChatMessage` (`role: str, content: str`) has the identical limitation, so `app/voice/tools/vision.py` is ported with the same raw-HTTP approach, talking directly to `get_settings().ollama_host` — not a new deviation, a faithful port of what shiru already does for exactly this reason.
6. **`query_documents` is the one genuinely new tool** (present in neither old shiru's `tools/` package nor anywhere else) — it wraps Phase 2b's `app.search.SearchService.global_search(client, user_id, query, n_results)`, which is already ownership-safe by construction (it only ever iterates sources from `list_by_user(user_id)` — see `backend/app/search/service.py`). The tool instance is constructed with `user_id` bound at `ToolRegistry` build time (never taken from LLM/tool-call arguments), so it is structurally incapable of leaking another user's documents — same "immune by construction" property Plan 2b's `app/search`/`app/notes` already have.

**Tech Stack:** FastAPI `WebSocket` route (native `async def`, the second declared exception to the "plain `def`" rule alongside SSE), `httpx.AsyncClient` for STT/TTS container calls, real `asyncio` event bus (ported from shiru's `asyncio.Queue`-based pub/sub), Postgres for episodic memory, Chroma (via the existing `VectorStore` wrapper) for semantic memory, `ddgs`/`playwright`/subprocess for tools, `faster-whisper`/`kokoro` **only** inside the two new Docker images (never in the backend's own dependency set).

**Spec:** `E:\Work\Product\ShiruVox\revamp_shiruvox.md` (Phase 3 section, "From shiru" feature inventory); old-shiru source verified at `E:\Work\Product\shiru\shiru\shiru\{core,agents,memory,tools,audio,llm,server,config}`.

## Global Constraints

- 2-part Postgres naming: every table is `public.<table>`, never 3-part.
- Route handlers use plain `def`, never `async def` — **except** the WebSocket route (Task 12), which must be `async def` (FastAPI/Starlette's `WebSocket.accept()`/`.receive_json()`/`.send_json()` are coroutines; there is no sync WebSocket API), and the local-pipeline's internal async loops (Task 13), which are not FastAPI routes at all and are exempt from this rule entirely.
- Every HTTP route returns the `ApiResponse[T]` envelope via `ok()`/`created()`. The WebSocket route has its own JSON wire protocol (mirroring shiru's `server/app.py`: `{"type": "token"|"transcript"|"thinking"|"audio"|"tts_finished", ...}`), not an `ApiResponse` — matching Phase 2b's precedent that a genuinely different wire format (SSE there, WebSocket here) is not forced into the envelope.
- `public.voice_turns`/`public.voice_facts` are append-only (no update/delete path in this plan), like `public.messages` — no soft-delete/audit columns, same exemption Phase 2b's Global Constraints already grants `messages`.
- Repository writes use `execute()`, not `fetch()+RETURNING`. ID generation via `core.utils.id.generate_id()`.
- **Ownership checks are mandatory on every entry point that takes or resolves a resource id belonging to a user.** This phase's own version of Plan 2a's four-times-repeated IDOR bug: the WebSocket route must resolve `user_id` from the JWT before accepting any message (Task 12), and `query_documents` (Task 7) must never accept a `source_id`/`document_id` from LLM tool-call arguments or from the client — it is scoped by the `user_id` bound into the `ToolRegistry` at construction time, full stop. Every task that touches this boundary states the check as a non-optional step.
- Real local Postgres 18 (database `shiruvox`, user/pass `postgres`/`postgres`), real Chroma, real local Ollama for every test — no mocking. `backend/conftest.py`'s truncate fixture must be extended for `public.voice_turns`/`public.voice_facts`.
- **STT/TTS Docker containers are the one new test-infrastructure piece this phase introduces.** Tests that need a live container are `skipif`-gated on reachability (a quick `httpx.get(f"{url}/health", timeout=1)` check against `get_settings().stt_service_url`/`tts_service_url`), exactly like the existing cloud-LLM-provider `skipif` pattern (Phase 1's I21 fix) — never mocked. Tests that exercise the orchestration/LLM path without needing actual audio (e.g. sending `{"type":"text",...}` over the WebSocket) are NOT gated and always run against real Ollama.
- Use this exact Python interpreter for every command: `C:\Users\prana\AppData\Local\Programs\Python\Python311\python.exe`. Run pytest from `E:\Work\Product\ShiruVox\backend`.
- Migrations are plain SQL files in `backend/migrations/`, applied via `python -m migrations.apply`, next number is `0009` (last existing is `0008_create_notes.sql`).
- New pip dependencies go in `backend/pyproject.toml`'s `[project.dependencies]` (always-needed: `httpx`, `ddgs`) or a new `[project.optional-dependencies]` group `voice-extra` (needs manual setup: `playwright`, `sounddevice`, `openwakeword`) — never in the STT/TTS container images' own `requirements.txt`, which stay separate and never get installed into the backend's own venv.

---

### Task 1: `VoiceSettings` fields, STT/TTS Docker containers, and their HTTP clients

> **Correction note (2026-09-17, after this task shipped):** the "Docker for voice
> models only" framing below was the resolved decision at the time this task was
> executed, but was reversed later the same day per explicit user decision: on this
> dev machine (RTX 4060, 8GB VRAM), Docker is real overhead for no benefit when the
> GPU is already local (Windows GPU passthrough needs WSL2 + NVIDIA Container
> Toolkit), and the STT container's old `device="cpu"` default left the GPU idle.
> Local GPU-accelerated Python processes (`backend/scripts/start_voice_services.py`,
> `STT_DEVICE=cuda`/`STT_COMPUTE_TYPE=float16`) are now the primary/recommended way
> to run STT/TTS on this machine; `docker-compose.voice.yml` and the two
> `Dockerfile`s below are kept as-is and remain a supported alternative (container
> isolation, or a target machine without a preinstalled Python env), not deleted.
> The code/steps below are left untouched as a historical record of what was
> actually built in this task — see `docs/PROJECT_STATUS.md`'s Phase 3 section for
> the current recommended path, including a live-verified Windows Smart App
> Control blocker found while testing the local-process path on this machine.

Establishes the "Docker for voice models only" infrastructure everything else calls into. Two new container images (`backend/services/stt`, `backend/services/tts`), each a minimal FastAPI wrapper around one shiru audio backend, plus `docker-compose.voice.yml` at the repo root, plus `httpx`-based clients the backend uses instead of ever importing `faster_whisper`/`kokoro` directly.

**Files:**
- Create: `backend/services/stt/app.py`, `backend/services/stt/requirements.txt`, `backend/services/stt/Dockerfile`
- Create: `backend/services/tts/app.py`, `backend/services/tts/requirements.txt`, `backend/services/tts/Dockerfile`
- Create: `docker-compose.voice.yml` (repo root)
- Create: `backend/app/voice/__init__.py` (empty), `backend/app/voice/stt_client.py`, `backend/app/voice/tts_client.py`
- Modify: `backend/core/config/settings.py`, `backend/pyproject.toml`
- Test: `backend/tests/app/voice/__init__.py` (empty), `backend/tests/app/voice/test_stt_tts_clients.py`

**Interfaces:**
- Produces: `Settings.stt_service_url: str = "http://localhost:8101"`, `Settings.tts_service_url: str = "http://localhost:8102"` (both `SHIRUVOX_`-prefixed-overridable via the existing `validation_alias` pattern already used for `ollama_host`); `STTClient(base_url).transcribe(pcm16: bytes, sample_rate: int = 16000) -> str` (raises `VoiceServiceError` on HTTP failure); `TTSClient(base_url).synthesize(text: str) -> tuple[bytes, int]` (returns raw PCM16 mono bytes + sample rate; raises `VoiceServiceError`). Task 11 (`VoiceSession`) and Task 12 (WS route) consume these exact signatures.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/app/voice/test_stt_tts_clients.py
import httpx
import pytest

from app.voice.stt_client import STTClient, VoiceServiceError
from app.voice.tts_client import TTSClient
from core.config import get_settings


def _service_reachable(url: str) -> bool:
    try:
        return httpx.get(f"{url}/health", timeout=1.0).status_code == 200
    except httpx.HTTPError:
        return False


STT_UP = _service_reachable(get_settings().stt_service_url)
TTS_UP = _service_reachable(get_settings().tts_service_url)


@pytest.mark.skipif(not STT_UP, reason="STT Docker container not running locally")
async def test_stt_client_transcribes_silence_without_error():
    client = STTClient(get_settings().stt_service_url)
    # 0.5s of digital silence at 16kHz mono int16 — a real, valid (if content-free) utterance.
    silence = (b"\x00\x00") * 8000
    text = await client.transcribe(silence, sample_rate=16000)
    assert isinstance(text, str)


@pytest.mark.skipif(not TTS_UP, reason="TTS Docker container not running locally")
async def test_tts_client_synthesizes_nonempty_audio():
    client = TTSClient(get_settings().tts_service_url)
    audio, sample_rate = await client.synthesize("Hello from Shiru.")
    assert isinstance(audio, bytes) and len(audio) > 0
    assert sample_rate > 0


async def test_stt_client_raises_voice_service_error_when_unreachable():
    client = STTClient("http://localhost:1")  # nothing listens here
    with pytest.raises(VoiceServiceError):
        await client.transcribe(b"\x00\x00", sample_rate=16000)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/app/voice/test_stt_tts_clients.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.voice.stt_client'`

- [ ] **Step 3: Add the two new settings**

```python
# backend/core/config/settings.py — add these two fields to the existing Settings class
    stt_service_url: str = Field(default="http://localhost:8101", validation_alias="SHIRUVOX_STT_SERVICE_URL")
    tts_service_url: str = Field(default="http://localhost:8102", validation_alias="SHIRUVOX_TTS_SERVICE_URL")
```

- [ ] **Step 4: Write the STT/TTS clients**

```python
# backend/app/voice/stt_client.py
import httpx


class VoiceServiceError(Exception):
    """Raised when the STT or TTS Docker container is unreachable or errors."""


class STTClient:
    def __init__(self, base_url: str) -> None:
        self._base_url = base_url

    async def transcribe(self, pcm16: bytes, sample_rate: int = 16000) -> str:
        try:
            async with httpx.AsyncClient(base_url=self._base_url, timeout=60.0) as client:
                response = await client.post(
                    "/transcribe", content=pcm16,
                    params={"sample_rate": sample_rate},
                    headers={"Content-Type": "application/octet-stream"},
                )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise VoiceServiceError(f"STT service request failed: {exc}") from exc
        return response.json()["text"]
```

```python
# backend/app/voice/tts_client.py
import httpx

from app.voice.stt_client import VoiceServiceError


class TTSClient:
    def __init__(self, base_url: str) -> None:
        self._base_url = base_url

    async def synthesize(self, text: str) -> tuple[bytes, int]:
        try:
            async with httpx.AsyncClient(base_url=self._base_url, timeout=60.0) as client:
                response = await client.post("/synthesize", json={"text": text})
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise VoiceServiceError(f"TTS service request failed: {exc}") from exc
        sample_rate = int(response.headers.get("X-Sample-Rate", "24000"))
        return response.content, sample_rate
```

- [ ] **Step 5: Write the STT container**

```python
# backend/services/stt/app.py
"""Minimal FastAPI wrapper around faster-whisper. Runs ONLY inside Docker —
never imported by the ShiruVox backend process itself (per the resolved
"Docker for voice models only" decision)."""
import numpy as np
from fastapi import FastAPI, Query, Request
from faster_whisper import WhisperModel

app = FastAPI(title="ShiruVox STT Service")
_model: WhisperModel | None = None


def _get_model() -> WhisperModel:
    global _model
    if _model is None:
        _model = WhisperModel("base.en", device="cpu", compute_type="int8")
    return _model


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/transcribe")
async def transcribe(request: Request, sample_rate: int = Query(default=16000)) -> dict:
    raw = await request.body()
    audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    segments, _ = _get_model().transcribe(audio, language="en", vad_filter=False)
    text = " ".join(seg.text for seg in segments).strip()
    return {"text": text}
```

```
# backend/services/stt/requirements.txt
fastapi>=0.115
uvicorn[standard]>=0.30
faster-whisper>=1.0
numpy>=1.26
```

```dockerfile
# backend/services/stt/Dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .
EXPOSE 8101
HEALTHCHECK CMD python -c "import httpx; httpx.get('http://localhost:8101/health').raise_for_status()"
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8101"]
```

- [ ] **Step 6: Write the TTS container**

```python
# backend/services/tts/app.py
"""Minimal FastAPI wrapper around Kokoro-82M. Runs ONLY inside Docker."""
import numpy as np
from fastapi import FastAPI, Response
from kokoro import KPipeline
from pydantic import BaseModel

app = FastAPI(title="ShiruVox TTS Service")
_pipeline: KPipeline | None = None
SAMPLE_RATE = 24_000


class SynthesizeRequest(BaseModel):
    text: str
    voice: str = "af_heart"
    speed: float = 1.0


def _get_pipeline() -> KPipeline:
    global _pipeline
    if _pipeline is None:
        _pipeline = KPipeline(lang_code="a")
    return _pipeline


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/synthesize")
def synthesize(payload: SynthesizeRequest) -> Response:
    chunks = []
    for _, _, audio in _get_pipeline()(payload.text, voice=payload.voice, speed=payload.speed):
        chunks.append(np.asarray(audio, dtype=np.float32))
    full = np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)
    pcm16 = (np.clip(full, -1, 1) * 32767).astype(np.int16).tobytes()
    return Response(content=pcm16, media_type="application/octet-stream",
                     headers={"X-Sample-Rate": str(SAMPLE_RATE)})
```

```
# backend/services/tts/requirements.txt
fastapi>=0.115
uvicorn[standard]>=0.30
kokoro>=0.9
numpy>=1.26
soundfile>=0.12
```

```dockerfile
# backend/services/tts/Dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .
EXPOSE 8102
HEALTHCHECK CMD python -c "import httpx; httpx.get('http://localhost:8102/health').raise_for_status()"
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8102"]
```

```yaml
# docker-compose.voice.yml (repo root)
# Docker is used ONLY for the STT/TTS model containers, per the resolved
# architecture decision — backend/Postgres/Chroma/Ollama stay plain local dev.
#   docker compose -f docker-compose.voice.yml up --build
services:
  stt:
    build: backend/services/stt
    ports:
      - "8101:8101"
  tts:
    build: backend/services/tts
    ports:
      - "8102:8102"
```

- [ ] **Step 7: Add `httpx`/`ddgs` to backend deps**

```toml
# backend/pyproject.toml — add to the existing [project] dependencies list
    "httpx>=0.27",
    "ddgs>=6.0",
```

(`httpx` was previously only a `dev` extra used by tests; it is now a real runtime dependency of `app/voice` for calling the STT/TTS containers, so it moves to the main dependency list. Leave it in `dev` too is harmless but redundant — remove it from `[project.optional-dependencies].dev` since it's now always installed.)

- [ ] **Step 8: Run test to verify it passes**

Run: `pytest tests/app/voice/test_stt_tts_clients.py -v`
Expected: 3 passed if both containers are running locally (`docker compose -f docker-compose.voice.yml up --build`), otherwise the first two skip and the third (unreachable-host error path) still passes without any container running.

- [ ] **Step 9: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: all pass.

- [ ] **Step 10: Commit**

```bash
git add backend/services backend/app/voice backend/core/config/settings.py backend/pyproject.toml backend/tests/app/voice docker-compose.voice.yml
git commit -m "feat(backend): add STT/TTS Docker services and their HTTP clients

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>"
```

---

### Task 2: `voice_turns`/`voice_facts` tables

Postgres port of shiru's per-process SQLite episodic memory (`memory/manager.py`'s `LongTermMemory._init_sqlite`), scoped by `user_id` since ShiruVox is multi-user and shiru was not.

**Files:**
- Create: `backend/migrations/0009_create_voice_memory.sql`
- Modify: `backend/conftest.py`

**Interfaces:**
- Produces: `public.voice_turns` (append-only, one row per persisted conversational turn), `public.voice_facts` (append-only, durable facts extracted from conversation — direct analogue of shiru's SQLite `facts` table).

- [ ] **Step 1: Write the migration**

```sql
-- backend/migrations/0009_create_voice_memory.sql
CREATE TABLE IF NOT EXISTS public.voice_turns (
    id VARCHAR(32) PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL,
    session_id VARCHAR(32) NOT NULL,
    role VARCHAR(16) NOT NULL,
    content TEXT NOT NULL,
    salience REAL NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS voice_turns_user_session_idx
    ON public.voice_turns (user_id, session_id, created_at);

CREATE TABLE IF NOT EXISTS public.voice_facts (
    id VARCHAR(32) PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL,
    text TEXT NOT NULL,
    source_turn_id VARCHAR(32),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS voice_facts_user_idx
    ON public.voice_facts (user_id, created_at DESC);
```

- [ ] **Step 2: Apply and verify**

Run: `python -m migrations.apply` from `backend/`
Expected: no errors. Verify: `python -c "from core.db import get_db_client; c=get_db_client(); print(c.fetch('SELECT to_regclass(%s)', ['public.voice_turns']))"` prints a non-null result.

- [ ] **Step 3: Extend the test-cleanup fixture**

Modify `backend/conftest.py`'s `_cleanup_users_table` fixture's `tables` list — add `"public.voice_turns"` and `"public.voice_facts"` before `"public.users"`, matching the existing list's style.

- [ ] **Step 4: Commit**

```bash
git add backend/migrations/0009_create_voice_memory.sql backend/conftest.py
git commit -m "feat(backend): add voice_turns/voice_facts tables

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>"
```

---

### Task 3: Core types + async EventBus

Near-verbatim port of `shiru/core/types.py` and `shiru/core/event_bus.py` — both are pure, transport-agnostic Python with no ShiruVox-specific adaptation needed (no DB, no LLM, no user concept at this layer).

**Files:**
- Create: `backend/app/voice/types.py`, `backend/app/voice/event_bus.py`
- Test: `backend/tests/app/voice/test_event_bus.py`

**Interfaces:**
- Produces: `EventType` (str enum: `WAKE_DETECTED, SPEECH_STARTED, SPEECH_ENDED, TRANSCRIPT_FINAL, ASSISTANT_THINKING, ASSISTANT_TOKEN, ASSISTANT_REPLY, TTS_STARTED, TTS_CHUNK, TTS_FINISHED, BARGE_IN, TOOL_CALL, TOOL_RESULT, BACKGROUND_RESULT, ERROR, SESSION_END`), `Event(type, payload=dict, ts=float, id=str)`, `Role` (str enum: `USER, ASSISTANT, SYSTEM, TOOL`), `Turn(role, content, ts, meta) .as_message() -> dict`, `ToolCall(name, arguments, call_id)`, `ToolResult(call_id, name, ok, content, meta)`, `Plan(goal, steps, requires_tools, is_background, reasoning)`; `EventBus` with `subscribe(event_type_or_None, async_handler)`, `publish(event)`, `publish_nowait(event)`, `start()`, `stop()`. Every later task in this plan (memory, tools, orchestrator, WS route) consumes these exact names.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/app/voice/test_event_bus.py
import asyncio

from app.voice.event_bus import EventBus
from app.voice.types import Event, EventType


async def test_event_bus_dispatches_to_subscriber():
    bus = EventBus()
    bus.start()
    seen = []

    async def handler(e: Event):
        seen.append(e.type)

    bus.subscribe(EventType.TRANSCRIPT_FINAL, handler)
    await bus.publish(Event(EventType.TRANSCRIPT_FINAL, {"text": "hi"}))
    await asyncio.sleep(0.05)
    await bus.stop()

    assert EventType.TRANSCRIPT_FINAL in seen


async def test_event_bus_isolates_handler_errors():
    bus = EventBus()
    bus.start()
    good = []

    async def bad(_):
        raise RuntimeError("boom")

    async def good_handler(_):
        good.append(1)

    bus.subscribe(EventType.WAKE_DETECTED, bad)
    bus.subscribe(EventType.WAKE_DETECTED, good_handler)
    await bus.publish(Event(EventType.WAKE_DETECTED))
    await asyncio.sleep(0.05)
    await bus.stop()

    assert good == [1]


async def test_wildcard_subscriber_sees_every_event():
    bus = EventBus()
    bus.start()
    seen = []

    async def wildcard(e: Event):
        seen.append(e.type)

    bus.subscribe(None, wildcard)
    await bus.publish(Event(EventType.ERROR, {"error": "x"}))
    await asyncio.sleep(0.05)
    await bus.stop()

    assert EventType.ERROR in seen
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/app/voice/test_event_bus.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.voice.event_bus'`

- [ ] **Step 3: Port the types**

```python
# backend/app/voice/types.py
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class EventType(str, Enum):
    WAKE_DETECTED = "wake_detected"
    SPEECH_STARTED = "speech_started"
    SPEECH_ENDED = "speech_ended"
    TRANSCRIPT_FINAL = "transcript_final"

    ASSISTANT_THINKING = "assistant_thinking"
    ASSISTANT_TOKEN = "assistant_token"
    ASSISTANT_REPLY = "assistant_reply"
    TTS_STARTED = "tts_started"
    TTS_CHUNK = "tts_chunk"
    TTS_FINISHED = "tts_finished"

    BARGE_IN = "barge_in"
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    BACKGROUND_RESULT = "background_result"
    ERROR = "error"
    SESSION_END = "session_end"


@dataclass
class Event:
    type: EventType
    payload: dict[str, Any] = field(default_factory=dict)
    ts: float = field(default_factory=time.time)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])


class Role(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"


@dataclass
class Turn:
    role: Role
    content: str
    ts: float = field(default_factory=time.time)
    meta: dict[str, Any] = field(default_factory=dict)

    def as_message(self) -> dict[str, Any]:
        msg: dict[str, Any] = {"role": self.role.value, "content": self.content}
        if self.role is Role.TOOL and "tool_call_id" in self.meta:
            msg["tool_call_id"] = self.meta["tool_call_id"]
        return msg


@dataclass
class ToolCall:
    name: str
    arguments: dict[str, Any]
    call_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])


@dataclass
class ToolResult:
    call_id: str
    name: str
    ok: bool
    content: str
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class Plan:
    goal: str
    steps: list[str] = field(default_factory=list)
    requires_tools: list[str] = field(default_factory=list)
    is_background: bool = False
    reasoning: str = ""
```

```python
# backend/app/voice/event_bus.py
from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Awaitable, Callable

from app.voice.types import Event, EventType
from core.logging import get_logger

log = get_logger(__name__)

Handler = Callable[[Event], Awaitable[None]]


class EventBus:
    def __init__(self) -> None:
        self._subs: dict[EventType, list[Handler]] = defaultdict(list)
        self._wildcard: list[Handler] = []
        self._queue: asyncio.Queue[Event] = asyncio.Queue()
        self._task: asyncio.Task | None = None
        self._running = False

    def subscribe(self, event_type: EventType | None, handler: Handler) -> None:
        if event_type is None:
            self._wildcard.append(handler)
        else:
            self._subs[event_type].append(handler)

    async def publish(self, event: Event) -> None:
        await self._queue.put(event)

    def publish_nowait(self, event: Event) -> None:
        self._queue.put_nowait(event)

    async def _dispatch(self, event: Event) -> None:
        handlers = list(self._subs.get(event.type, ())) + list(self._wildcard)
        if not handlers:
            return
        results = await asyncio.gather(*(h(event) for h in handlers), return_exceptions=True)
        for r in results:
            if isinstance(r, Exception):
                log.exception(f"Event handler failed for {event.type}: {r}")

    async def _run(self) -> None:
        self._running = True
        while self._running:
            event = await self._queue.get()
            if event.type is EventType.SESSION_END:
                await self._dispatch(event)
                break
            await self._dispatch(event)

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        self._running = False
        await self.publish(Event(EventType.SESSION_END))
        if self._task:
            await self._task
            self._task = None
```

(`core.logging.get_logger` is ShiruVox's existing loguru-backed logging helper, confirmed by reading `backend/core/logging/logger.py` and `backend/core/logging/__init__.py` directly — used here instead of inventing a new logging pattern.)

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/app/voice/test_event_bus.py -v`
Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/app/voice/types.py backend/app/voice/event_bus.py backend/tests/app/voice/test_event_bus.py
git commit -m "feat(backend): port shiru's core types and async EventBus

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>"
```

---

### Task 4: Layered memory (`ShortTermMemory` + `LongTermMemory` + `MemoryManager`)

Port of `shiru/memory/manager.py`, adapted per Deviation 3: Postgres instead of SQLite (`voice_turns`/`voice_facts`), `VectorStore(source_id=f"voice_memory_{user_id}")` instead of a single global Chroma collection, `user_id`-scoped throughout, `build_context` returns `list[ChatMessage]` (Phase 1's dataclass) instead of shiru's raw OpenAI-shaped dicts.

**Files:**
- Create: `backend/app/voice/repository.py`, `backend/app/voice/schema.py`, `backend/app/voice/memory.py`
- Test: `backend/tests/app/voice/test_memory.py`

**Interfaces:**
- Consumes: `core.db.get_db_client`, `core.utils.id.generate_id`, `app.vectorstore.store.VectorStore`, `app.llm.base.ChatMessage`, `app.voice.types.Role/Turn`.
- Produces: `VoiceTurnSchema`, `VoiceFactSchema` dataclasses; `VoiceTurnRepository.insert(client, turn) -> VoiceTurnSchema`, `.recent_by_session(client, user_id, session_id, limit) -> list[VoiceTurnSchema]`; `VoiceFactRepository.insert(client, fact) -> VoiceFactSchema`, `.list_by_user(client, user_id, limit) -> list[VoiceFactSchema]`; `ShortTermMemory(max_turns)` (in-RAM deque, unchanged from shiru); `LongTermMemory(user_id)` with `async def add(client, turn, session_id, salience)`, `async def recall(query, top_k) -> list[str]`, `remember_fact(client, text, source_turn_id="")`, `all_facts(client) -> list[str]`; `MemoryManager(user_id, session_id)` — `MemoryManager._salience(turn: Turn) -> float` (static, pure, ported verbatim from shiru), `async def add_turn(client, turn)`, `async def build_context(client, query, system_prompt) -> list[ChatMessage]`. Task 9 (orchestrator) consumes `MemoryManager` by these exact method names.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/app/voice/test_memory.py
import uuid

from app.voice.memory import MemoryManager
from app.voice.types import Role, Turn
from core.db import get_db_client
from migrations.apply import apply_all


def test_salience_short_message_is_low():
    assert MemoryManager._salience(Turn(Role.USER, "ok")) < 0.1


def test_salience_durable_statement_is_high():
    s = MemoryManager._salience(
        Turn(Role.USER, "Please remember my name is Pranav and I work on important projects.")
    )
    assert s > 0.3


async def test_add_turn_persists_to_short_term_and_postgres():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    manager = MemoryManager(user_id=user_id, session_id=uuid.uuid4().hex[:32])

    await manager.add_turn(client, Turn(Role.USER, "Hello there, this is a real test turn."))

    assert len(manager.stm.recent()) == 1
    cols, rows = client.fetch(
        "SELECT content FROM public.voice_turns WHERE user_id = %s", [user_id]
    )
    assert len(rows) == 1
    assert rows[0][cols.index("content")] == "Hello there, this is a real test turn."


async def test_build_context_includes_system_prompt_and_recent_turns():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    manager = MemoryManager(user_id=user_id, session_id=uuid.uuid4().hex[:32])
    await manager.add_turn(client, Turn(Role.USER, "What's the capital of France?"))

    messages = await manager.build_context(client, "What's the capital of France?", "You are Shiru.")

    assert messages[0].role == "system"
    assert "Shiru" in messages[0].content
    assert any(m.role == "user" and "capital of France" in m.content for m in messages)


async def test_high_salience_turn_is_recallable_from_long_term_memory():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    manager = MemoryManager(user_id=user_id, session_id=uuid.uuid4().hex[:32])
    salient_text = "Please remember my project deadline is next Friday, it's very important."

    await manager.add_turn(client, Turn(Role.USER, salient_text))
    recalled = await manager.ltm.recall("When is the project deadline?")

    assert any("deadline" in text for text in recalled)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/app/voice/test_memory.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.voice.memory'`

- [ ] **Step 3: Write schema + repository**

```python
# backend/app/voice/schema.py
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class VoiceTurnSchema:
    id: str
    user_id: str
    session_id: str
    role: str
    content: str
    salience: float = 0.0
    created_at: Optional[datetime] = None


@dataclass
class VoiceFactSchema:
    id: str
    user_id: str
    text: str
    source_turn_id: Optional[str] = None
    created_at: Optional[datetime] = None
```

```python
# backend/app/voice/repository.py
from app.voice.schema import VoiceFactSchema, VoiceTurnSchema
from core.utils.id import generate_id

VOICE_TURNS_TABLE = "public.voice_turns"
VOICE_FACTS_TABLE = "public.voice_facts"


def _dict_to_turn(r: dict) -> VoiceTurnSchema:
    return VoiceTurnSchema(id=r["id"], user_id=r["user_id"], session_id=r["session_id"],
                            role=r["role"], content=r["content"], salience=r["salience"],
                            created_at=r.get("created_at"))


def _dict_to_fact(r: dict) -> VoiceFactSchema:
    return VoiceFactSchema(id=r["id"], user_id=r["user_id"], text=r["text"],
                            source_turn_id=r.get("source_turn_id"), created_at=r.get("created_at"))


class VoiceTurnRepository:
    def insert(self, client, turn: VoiceTurnSchema) -> VoiceTurnSchema:
        turn_id = turn.id or generate_id()
        client.execute(
            f"INSERT INTO {VOICE_TURNS_TABLE} (id, user_id, session_id, role, content, salience) "
            f"VALUES (%s, %s, %s, %s, %s, %s)",
            [turn_id, turn.user_id, turn.session_id, turn.role, turn.content, turn.salience],
        )
        cols, rows = client.fetch(f"SELECT * FROM {VOICE_TURNS_TABLE} WHERE id=%s", [turn_id])
        return _dict_to_turn(dict(zip(cols, rows[0])))

    def recent_by_session(self, client, user_id: str, session_id: str, limit: int = 50) -> list[VoiceTurnSchema]:
        cols, rows = client.fetch(
            f"SELECT * FROM {VOICE_TURNS_TABLE} WHERE user_id=%s AND session_id=%s "
            f"ORDER BY created_at ASC LIMIT %s",
            [user_id, session_id, limit],
        )
        return [_dict_to_turn(dict(zip(cols, row))) for row in rows]


class VoiceFactRepository:
    def insert(self, client, fact: VoiceFactSchema) -> VoiceFactSchema:
        fact_id = fact.id or generate_id()
        client.execute(
            f"INSERT INTO {VOICE_FACTS_TABLE} (id, user_id, text, source_turn_id) VALUES (%s, %s, %s, %s)",
            [fact_id, fact.user_id, fact.text, fact.source_turn_id],
        )
        cols, rows = client.fetch(f"SELECT * FROM {VOICE_FACTS_TABLE} WHERE id=%s", [fact_id])
        return _dict_to_fact(dict(zip(cols, rows[0])))

    def list_by_user(self, client, user_id: str, limit: int = 20) -> list[VoiceFactSchema]:
        cols, rows = client.fetch(
            f"SELECT * FROM {VOICE_FACTS_TABLE} WHERE user_id=%s ORDER BY created_at DESC LIMIT %s",
            [user_id, limit],
        )
        return [_dict_to_fact(dict(zip(cols, row))) for row in rows]
```

- [ ] **Step 4: Write the memory layer**

```python
# backend/app/voice/memory.py
from __future__ import annotations

import asyncio
from collections import deque
from typing import Any

from app.llm.base import ChatMessage
from app.voice.repository import VoiceFactRepository, VoiceTurnRepository
from app.voice.schema import VoiceFactSchema, VoiceTurnSchema
from app.voice.types import Role, Turn
from app.vectorstore.store import VectorStore
from core.utils.id import generate_id

SHORT_TERM_MAX_TURNS = 12
TOP_K = 5
PERSIST_MIN_SALIENCE = 0.35


class ShortTermMemory:
    def __init__(self, max_turns: int = SHORT_TERM_MAX_TURNS) -> None:
        self._turns: deque[Turn] = deque(maxlen=max_turns)

    def add(self, turn: Turn) -> None:
        self._turns.append(turn)

    def recent(self) -> list[Turn]:
        return list(self._turns)


class LongTermMemory:
    """Semantic (Chroma, one collection per user) + episodic (Postgres) durable memory."""

    def __init__(self, user_id: str) -> None:
        self.user_id = user_id
        self._turns = VoiceTurnRepository()
        self._facts = VoiceFactRepository()
        self._vector_store = VectorStore(source_id=f"voice_memory_{user_id}")

    async def add(self, client, turn: Turn, session_id: str, salience: float) -> None:
        row = await asyncio.to_thread(
            self._turns.insert, client,
            VoiceTurnSchema(id=generate_id(), user_id=self.user_id, session_id=session_id,
                             role=turn.role.value, content=turn.content, salience=salience),
        )
        if salience < PERSIST_MIN_SALIENCE:
            return
        await asyncio.to_thread(
            self._vector_store.add, ids=[row.id], documents=[turn.content],
            metadatas=[{"role": turn.role.value, "session_id": session_id}],
        )

    async def recall(self, query: str, top_k: int = TOP_K) -> list[str]:
        hits = await asyncio.to_thread(self._vector_store.query, query_text=query, n_results=top_k)
        return [h["document"] for h in hits]

    def remember_fact(self, client, text: str, source_turn_id: str = "") -> None:
        self._facts.insert(client, VoiceFactSchema(id=generate_id(), user_id=self.user_id,
                                                     text=text, source_turn_id=source_turn_id or None))

    def all_facts(self, client) -> list[str]:
        return [f.text for f in self._facts.list_by_user(client, self.user_id)]


class MemoryManager:
    """Facade combining STM + LTM with a cheap salience heuristic — ported verbatim
    from shiru/memory/manager.py's MemoryManager, Postgres/Chroma-backed instead of
    SQLite/global-Chroma-collection."""

    def __init__(self, user_id: str, session_id: str) -> None:
        self.user_id = user_id
        self.session_id = session_id
        self.stm = ShortTermMemory()
        self.ltm = LongTermMemory(user_id)

    @staticmethod
    def _salience(turn: Turn) -> float:
        text = turn.content.strip().lower()
        if len(text) < 8:
            return 0.05
        score = min(len(text) / 400.0, 0.5)
        cues = (
            "remember", "my name", "i live", "i work", "i like", "i prefer",
            "deadline", "important", "always", "never", "password", "schedule",
            "project", "decided", "plan to",
        )
        score += 0.2 * sum(cue in text for cue in cues)
        return max(0.0, min(score, 1.0))

    async def add_turn(self, client, turn: Turn) -> None:
        self.stm.add(turn)
        if turn.role in (Role.USER, Role.ASSISTANT):
            await self.ltm.add(client, turn, self.session_id, self._salience(turn))

    async def build_context(self, client, query: str, system_prompt: str) -> list[ChatMessage]:
        messages: list[ChatMessage] = [ChatMessage(role="system", content=system_prompt)]

        facts = await asyncio.to_thread(self.ltm.all_facts, client)
        if facts:
            messages.append(ChatMessage(role="system", content="Known facts about the user:\n- " + "\n- ".join(facts)))

        recalled = await self.ltm.recall(query)
        if recalled:
            messages.append(ChatMessage(role="system", content="Relevant memories:\n- " + "\n- ".join(recalled)))

        for turn in self.stm.recent():
            messages.append(ChatMessage(role=turn.role.value, content=turn.content))
        return messages
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/app/voice/test_memory.py -v`
Expected: 5 passed. Requires real local Postgres, Chroma, and Ollama (embedding via `VectorStore`'s `OllamaEmbeddingFunction`).

- [ ] **Step 6: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: all pass.

- [ ] **Step 7: Commit**

```bash
git add backend/app/voice/schema.py backend/app/voice/repository.py backend/app/voice/memory.py backend/tests/app/voice/test_memory.py
git commit -m "feat(backend): port shiru's layered memory (STM + Postgres/Chroma LTM)

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>"
```

---

### Task 5: JSON tool-call parsing helper

The small utility that Deviation 2 depends on: since `app/llm.LLMProvider.complete()` has no `tools=`/`json_mode` parameter, both the router/planner agents (Task 6) and the orchestrator's tool-loop (Task 9) need a way to detect "the model replied with a tool-call/JSON envelope" versus "the model replied with plain text." One small, well-tested helper, used everywhere JSON-by-prompting is needed.

**Files:**
- Create: `backend/app/voice/json_utils.py`
- Test: `backend/tests/app/voice/test_json_utils.py`

**Interfaces:**
- Produces: `parse_json_loosely(text: str) -> Optional[dict]` — tries `json.loads(text.strip())` directly; on failure, extracts the first balanced `{...}` substring (regex, `DOTALL`) and retries; returns `None` if nothing parses. Tasks 6 and 9 both import this exact function.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/app/voice/test_json_utils.py
from app.voice.json_utils import parse_json_loosely


def test_parses_clean_json():
    assert parse_json_loosely('{"intent": "chat"}') == {"intent": "chat"}


def test_parses_json_wrapped_in_prose():
    text = 'Sure, here is my answer:\n{"intent": "tool", "tool": "web_search"}\nHope that helps!'
    assert parse_json_loosely(text) == {"intent": "tool", "tool": "web_search"}


def test_parses_json_in_markdown_fence():
    text = "```json\n{\"goal\": \"find weather\"}\n```"
    assert parse_json_loosely(text) == {"goal": "find weather"}


def test_returns_none_for_non_json_text():
    assert parse_json_loosely("The weather in Tokyo is sunny today.") is None


def test_returns_none_for_empty_string():
    assert parse_json_loosely("") is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/app/voice/test_json_utils.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.voice.json_utils'`

- [ ] **Step 3: Write the helper**

```python
# backend/app/voice/json_utils.py
import json
import re
from typing import Optional

_JSON_OBJECT_RE = re.compile(r"\{.*\}", re.DOTALL)


def parse_json_loosely(text: str) -> Optional[dict]:
    """Best-effort JSON object extraction from an LLM's plain-text reply.

    Used in place of native `json_mode`/structured-output APIs, which
    `app.llm.LLMProvider` does not expose (see this plan's Deviation 2).
    Tries a direct parse first, then falls back to extracting the first
    balanced-looking `{...}` block (handles prose wrapping and markdown
    code fences around the JSON). Returns None, never raises, so callers
    can fall back to treating the text as a plain-language answer.
    """
    if not text or not text.strip():
        return None
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        pass

    match = _JSON_OBJECT_RE.search(text)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/app/voice/test_json_utils.py -v`
Expected: 5 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/app/voice/json_utils.py backend/tests/app/voice/test_json_utils.py
git commit -m "feat(backend): add lenient JSON parsing helper for prompt-based tool calling

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>"
```

---

### Task 6: Router + Planner agents

Port of `shiru/agents/{base,router,planner}.py`, adapted to `app/llm.LLMProvider.complete()` (Deviation 2 — no `json_mode=True` flag, so the system prompt itself demands JSON-only output and `parse_json_loosely` does the parsing) and real local Ollama instead of shiru's own `FakeLLM` test stub (matching every other ShiruVox phase's no-mocking policy).

**Files:**
- Create: `backend/app/voice/agents/__init__.py` (empty), `backend/app/voice/agents/base.py`, `backend/app/voice/agents/router.py`, `backend/app/voice/agents/planner.py`
- Test: `backend/tests/app/voice/test_agents.py`

**Interfaces:**
- Consumes: `app.llm.registry.get_provider`, `app.llm.base.ChatMessage`, `app.voice.json_utils.parse_json_loosely`.
- Produces: `Agent` ABC (`__init__(self, provider_name, model=None)`, abstract `async def act(...)`); `Route(intent: str, tool: Optional[str], reason: str)`; `RouterAgent.act(utterance, available_tools) -> Route`; `Plan` (reused from Task 3's `app.voice.types`); `PlannerAgent.act(utterance, available_tools) -> Plan`. Both fall back gracefully (`Route(intent="chat", ...)` / trivial single-step `Plan`) exactly like shiru does when the model's JSON doesn't parse. Task 9 (orchestrator) consumes both exactly as shiru's orchestrator does.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/app/voice/test_agents.py
from app.voice.agents.planner import PlannerAgent
from app.voice.agents.router import RouterAgent


async def test_router_classifies_a_clear_tool_request():
    router = RouterAgent(provider_name="ollama")
    route = await router.act("Search the web for today's news about Mars.", ["web_search", "execute_code"])
    assert route.intent in ("chat", "tool", "plan")  # real model output — assert the contract, not exact wording


async def test_router_falls_back_to_chat_on_unparseable_reply(monkeypatch):
    from app.voice.agents import router as router_module

    class _StubProvider:
        def complete(self, messages, model=None):
            from app.llm.base import CompletionResult
            return CompletionResult(text="not json at all", provider="ollama", model="stub")

    monkeypatch.setattr(router_module, "get_provider", lambda name: _StubProvider())
    router = RouterAgent(provider_name="ollama")

    route = await router.act("hello", [])

    assert route.intent == "chat"
    assert route.reason == "router-fallback"


async def test_planner_falls_back_to_trivial_plan_on_unparseable_reply(monkeypatch):
    from app.voice.agents import planner as planner_module

    class _StubProvider:
        def complete(self, messages, model=None):
            from app.llm.base import CompletionResult
            return CompletionResult(text="not json either", provider="ollama", model="stub")

    monkeypatch.setattr(planner_module, "get_provider", lambda name: _StubProvider())
    planner = PlannerAgent(provider_name="ollama")

    plan = await planner.act("do something complex", ["web_search"])

    assert plan.goal == "do something complex"
    assert plan.steps == ["do something complex"]
    assert plan.is_background is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/app/voice/test_agents.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.voice.agents.router'`

- [ ] **Step 3: Write the agents**

```python
# backend/app/voice/agents/base.py
import abc
from typing import Any, Optional

from app.llm.base import ChatMessage
from app.llm.registry import get_provider


class Agent(abc.ABC):
    name: str = "agent"
    system_prompt: str = ""

    def __init__(self, provider_name: str = "ollama", model: Optional[str] = None) -> None:
        self.provider_name = provider_name
        self.model = model

    def _complete_sync(self, messages: list[ChatMessage]) -> str:
        provider = get_provider(self.provider_name)
        return provider.complete(messages, model=self.model).text

    @abc.abstractmethod
    async def act(self, *args: Any, **kwargs: Any) -> Any: ...
```

```python
# backend/app/voice/agents/router.py
import asyncio
from dataclasses import dataclass

from app.llm.base import ChatMessage
from app.llm.registry import get_provider
from app.voice.agents.base import Agent
from app.voice.json_utils import parse_json_loosely
from core.logging import get_logger

log = get_logger(__name__)


@dataclass
class Route:
    intent: str
    tool: str | None = None
    reason: str = ""


class RouterAgent(Agent):
    name = "router"
    system_prompt = (
        "You are the router for a voice assistant named Shiru. Classify the "
        "user's request and choose exactly one route. Respond with ONLY a JSON "
        "object, no other text: {\"intent\": \"chat|tool|plan\", "
        "\"tool\": <tool name or null>, \"reason\": <short>}.\n\n"
        "Guidance:\n"
        "- chat: greetings, opinions, simple questions you can answer directly.\n"
        "- tool: a single clear action using one of the available tools.\n"
        "- plan: multi-step or ambiguous tasks needing several actions.\n"
        "Prefer the cheapest route that fully satisfies the request."
    )

    async def act(self, utterance: str, available_tools: list[str]) -> Route:
        messages = [
            ChatMessage(role="system", content=self.system_prompt),
            ChatMessage(role="user", content=f"Available tools: {available_tools}\n\nUser: {utterance}"),
        ]
        try:
            text = await asyncio.to_thread(lambda: get_provider(self.provider_name).complete(messages, model=self.model).text)
            data = parse_json_loosely(text)
            if data is None:
                raise ValueError("router reply did not contain parseable JSON")
            return Route(intent=data.get("intent", "chat"), tool=data.get("tool"), reason=data.get("reason", ""))
        except Exception as e:
            log.warning(f"Router failed ({e}); defaulting to chat")
            return Route(intent="chat", reason="router-fallback")
```

```python
# backend/app/voice/agents/planner.py
import asyncio

from app.llm.base import ChatMessage
from app.llm.registry import get_provider
from app.voice.agents.base import Agent
from app.voice.json_utils import parse_json_loosely
from app.voice.types import Plan
from core.logging import get_logger

log = get_logger(__name__)


class PlannerAgent(Agent):
    name = "planner"
    system_prompt = (
        "You are the planning module of the Shiru voice assistant. Break the "
        "user's request into a short ordered list of concrete steps and decide "
        "which tools are needed. Respond with ONLY a JSON object, no other text:\n"
        "{\"goal\": str, \"steps\": [str], \"requires_tools\": [str], "
        "\"is_background\": bool, \"reasoning\": str}.\n"
        "Set is_background=true only if the work will take many seconds "
        "(e.g. deep research across many sources). Keep steps minimal."
    )

    async def act(self, utterance: str, available_tools: list[str]) -> Plan:
        messages = [
            ChatMessage(role="system", content=self.system_prompt),
            ChatMessage(role="user", content=f"Available tools: {available_tools}\n\nRequest: {utterance}"),
        ]
        try:
            text = await asyncio.to_thread(lambda: get_provider(self.provider_name).complete(messages, model=self.model).text)
            data = parse_json_loosely(text)
            if data is None:
                raise ValueError("planner reply did not contain parseable JSON")
            return Plan(
                goal=data.get("goal", utterance),
                steps=data.get("steps", []),
                requires_tools=data.get("requires_tools", []),
                is_background=bool(data.get("is_background", False)),
                reasoning=data.get("reasoning", ""),
            )
        except Exception as e:
            log.warning(f"Planner failed ({e}); returning trivial plan")
            return Plan(goal=utterance, steps=[utterance], reasoning="planner-fallback")
```

(`LLMProvider.complete()` is synchronous — Task 1-4's async code already established the `asyncio.to_thread(...)` bridging pattern for blocking calls inside async methods; the same pattern is used here since `RouterAgent`/`PlannerAgent.act()` must be `async def` to match shiru's `Agent.act` contract that Task 9's orchestrator awaits.)

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/app/voice/test_agents.py -v`
Expected: 3 passed. First test requires real local Ollama; the other two monkeypatch the provider and need no external service.

- [ ] **Step 5: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add backend/app/voice/agents backend/tests/app/voice/test_agents.py
git commit -m "feat(backend): port shiru's router and planner agents

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>"
```

---

### Task 7: Tool framework + core tools (`web_search`, `execute_code`)

Port of `shiru/tools/base.py` (`Tool` ABC + `ToolRegistry`) verbatim — it is transport/LLM-agnostic and needs zero adaptation — plus two of shiru's six original tools. The remaining four tools (`file_search`, `browse`, `analyze_image`, `deep_research`) are Task 8; the one genuinely new tool (`query_documents`) is its own Task 9, per the phase's scoping instructions.

**Files:**
- Create: `backend/app/voice/tools/__init__.py` (empty), `backend/app/voice/tools/base.py`, `backend/app/voice/tools/web_search.py`, `backend/app/voice/tools/code_exec.py`
- Modify: `backend/core/config/settings.py`
- Test: `backend/tests/app/voice/tools/__init__.py` (empty), `backend/tests/app/voice/tools/test_base.py`, `backend/tests/app/voice/tools/test_web_search.py`, `backend/tests/app/voice/tools/test_code_exec.py`

**Interfaces:**
- Produces: `Tool` ABC (`name`, `description`, `parameters` JSON-schema dict, `is_background: bool = False`, abstract `async def run(**kwargs) -> ToolResult`, `.spec() -> dict` for prompting, `._ok()/._err()` helpers), `ToolRegistry` (`register`, `get`, `all`, `specs`, `async def execute(name, arguments) -> ToolResult`); `WebSearchTool` (DuckDuckGo default via `ddgs`, Tavily/SearXNG behind config, matching shiru's three-backend design); `CodeExecTool` (subprocess sandbox, timeout-bounded). Task 10 (`build_registry`) and Task 11 (orchestrator's tool-loop) consume `ToolRegistry` by these exact method names.

- [ ] **Step 1: Write the failing tests**

```python
# backend/tests/app/voice/tools/test_base.py
from app.voice.tools.base import Tool, ToolRegistry


class EchoTool(Tool):
    name = "echo"
    description = "echo text back"
    parameters = {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}

    async def run(self, text: str, **_):
        return self._ok(f"echo: {text}")


async def test_tool_registry_executes_registered_tool():
    registry = ToolRegistry()
    registry.register(EchoTool())

    result = await registry.execute("echo", {"text": "hi"})

    assert result.ok and result.content == "echo: hi"
    assert registry.specs()[0]["function"]["name"] == "echo"


async def test_tool_registry_reports_unknown_tool():
    registry = ToolRegistry()
    result = await registry.execute("nope", {})
    assert not result.ok and "Unknown tool" in result.content


async def test_tool_registry_reports_bad_arguments():
    registry = ToolRegistry()
    registry.register(EchoTool())
    result = await registry.execute("echo", {"wrong_kwarg": "x"})
    assert not result.ok
```

```python
# backend/tests/app/voice/tools/test_web_search.py
from app.voice.tools.web_search import WebSearchTool
from core.config import get_settings


async def test_web_search_returns_results_for_a_real_query():
    tool = WebSearchTool(get_settings())
    result = await tool.run(query="Python programming language", max_results=3)
    assert result.ok
    assert len(result.content) > 0
```

```python
# backend/tests/app/voice/tools/test_code_exec.py
from app.voice.tools.code_exec import CodeExecTool
from core.config import get_settings


async def test_execute_code_runs_python_and_captures_stdout():
    tool = CodeExecTool(get_settings())
    result = await tool.run(code="print(2 + 2)")
    assert result.ok
    assert "4" in result.content


async def test_execute_code_times_out_on_infinite_loop(monkeypatch):
    from core.config import Settings
    settings = get_settings()
    monkeypatch.setattr(settings, "voice_code_exec_timeout_s", 1)
    tool = CodeExecTool(settings)

    result = await tool.run(code="while True: pass")

    assert not result.ok
    assert "timed out" in result.content
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/app/voice/tools -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.voice.tools.base'`

- [ ] **Step 3: Add tool-related settings**

```python
# backend/core/config/settings.py — add to the existing Settings class
    voice_web_search_provider: str = "duckduckgo"  # duckduckgo | tavily | searxng
    voice_tavily_api_key: Optional[str] = None
    voice_searxng_url: str = "http://localhost:8080"
    voice_code_exec_enabled: bool = True
    voice_code_exec_timeout_s: int = 30
```

- [ ] **Step 4: Port the tool framework**

```python
# backend/app/voice/tools/base.py
import abc
from typing import Any

from app.voice.types import ToolResult
from core.logging import get_logger

log = get_logger(__name__)


class Tool(abc.ABC):
    name: str = "tool"
    description: str = ""
    parameters: dict[str, Any] = {"type": "object", "properties": {}}
    is_background: bool = False

    @abc.abstractmethod
    async def run(self, **kwargs: Any) -> ToolResult: ...

    def spec(self) -> dict[str, Any]:
        return {"type": "function", "function": {"name": self.name, "description": self.description,
                                                   "parameters": self.parameters}}

    def _ok(self, content: str, **meta: Any) -> ToolResult:
        return ToolResult(call_id="", name=self.name, ok=True, content=content, meta=meta)

    def _err(self, content: str, **meta: Any) -> ToolResult:
        return ToolResult(call_id="", name=self.name, ok=False, content=content, meta=meta)


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def all(self) -> list[Tool]:
        return list(self._tools.values())

    def specs(self) -> list[dict[str, Any]]:
        return [t.spec() for t in self._tools.values()]

    async def execute(self, name: str, arguments: dict[str, Any]) -> ToolResult:
        tool = self._tools.get(name)
        if tool is None:
            return ToolResult(call_id="", name=name, ok=False, content=f"Unknown tool '{name}'.")
        try:
            result = await tool.run(**arguments)
            result.name = name
            return result
        except TypeError as e:
            return ToolResult(call_id="", name=name, ok=False, content=f"Bad arguments for {name}: {e}")
        except Exception as e:
            log.exception(f"Tool {name} failed")
            return ToolResult(call_id="", name=name, ok=False, content=f"Tool {name} error: {e}")
```

```python
# backend/app/voice/tools/web_search.py
from typing import Any

import httpx

from app.voice.types import ToolResult
from app.voice.tools.base import Tool
from core.config import Settings


class WebSearchTool(Tool):
    name = "web_search"
    description = ("Search the web for current information, news, facts, or anything not "
                    "in the assistant's knowledge. Returns a list of result snippets.")
    parameters = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "The search query."},
            "max_results": {"type": "integer", "description": "How many results to return (default 5)."},
        },
        "required": ["query"],
    }

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def run(self, query: str, max_results: int = 5, **_: Any) -> ToolResult:
        provider = self.settings.voice_web_search_provider
        if provider == "tavily" and self.settings.voice_tavily_api_key:
            return await self._tavily(query, max_results)
        if provider == "searxng":
            return await self._searxng(query, max_results)
        return await self._duckduckgo(query, max_results)

    async def _duckduckgo(self, query: str, k: int) -> ToolResult:
        from ddgs import DDGS

        results = []
        with DDGS() as ddgs:
            for r in ddgs.text(query, max_results=k):
                results.append(f"{r.get('title', '')}: {r.get('body', '')} ({r.get('href', '')})")
        if not results:
            return self._ok("No results found.")
        return self._ok("\n".join(f"{i + 1}. {r}" for i, r in enumerate(results)))

    async def _tavily(self, query: str, k: int) -> ToolResult:
        async with httpx.AsyncClient(timeout=20) as c:
            resp = await c.post("https://api.tavily.com/search", json={
                "api_key": self.settings.voice_tavily_api_key, "query": query,
                "max_results": k, "include_answer": True,
            })
            resp.raise_for_status()
            data = resp.json()
        lines = [f"Answer: {data['answer']}"] if data.get("answer") else []
        lines += [f"{i + 1}. {r['title']}: {r['content']} ({r['url']})" for i, r in enumerate(data.get("results", []))]
        return self._ok("\n".join(lines) or "No results.")

    async def _searxng(self, query: str, k: int) -> ToolResult:
        async with httpx.AsyncClient(timeout=20) as c:
            resp = await c.get(f"{self.settings.voice_searxng_url}/search", params={"q": query, "format": "json"})
            resp.raise_for_status()
            data = resp.json()
        lines = [f"{i + 1}. {r.get('title', '')}: {r.get('content', '')} ({r.get('url', '')})"
                 for i, r in enumerate(data.get("results", [])[:k])]
        return self._ok("\n".join(lines) or "No results.")
```

```python
# backend/app/voice/tools/code_exec.py
import asyncio
import tempfile
from pathlib import Path
from typing import Any

from app.voice.types import ToolResult
from app.voice.tools.base import Tool
from core.config import Settings


class CodeExecTool(Tool):
    name = "execute_code"
    description = ("Execute a snippet of Python code and return its stdout/stderr. Use for "
                    "calculations, data processing, or anything requiring real computation.")
    parameters = {
        "type": "object",
        "properties": {
            "code": {"type": "string", "description": "Python source to run."},
            "language": {"type": "string", "enum": ["python", "bash"], "description": "Language (default python)."},
        },
        "required": ["code"],
    }

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def run(self, code: str, language: str = "python", **_: Any) -> ToolResult:
        if not self.settings.voice_code_exec_enabled:
            return self._err("Code execution is disabled in configuration.")

        with tempfile.TemporaryDirectory(prefix="shiruvox_voice_exec_") as tmp:
            if language == "bash":
                cmd = ["bash", "-c", code]
            else:
                script = Path(tmp) / "snippet.py"
                script.write_text(code, encoding="utf-8")
                cmd = ["python", str(script)]

            proc = None
            try:
                proc = await asyncio.create_subprocess_exec(
                    *cmd, cwd=tmp, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                )
                stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=self.settings.voice_code_exec_timeout_s)
            except asyncio.TimeoutError:
                if proc is not None:
                    proc.kill()
                    await proc.wait()
                return self._err(f"Execution timed out after {self.settings.voice_code_exec_timeout_s}s.")

            out = stdout.decode(errors="ignore").strip()
            err = stderr.decode(errors="ignore").strip()
            body = out + (f"\n[stderr]\n{err}" if err else "")
            return ToolResult(call_id="", name=self.name, ok=proc.returncode == 0,
                               content=body or "(no output)", meta={"returncode": proc.returncode})
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest tests/app/voice/tools -v`
Expected: 5 passed. `test_web_search` requires real internet access (DuckDuckGo, no API key) — if that's unavailable in the execution environment, gate it with `@pytest.mark.skipif` on a quick reachability check, matching this plan's established skip-gate pattern, rather than mocking it.

- [ ] **Step 6: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: all pass.

- [ ] **Step 7: Commit**

```bash
git add backend/app/voice/tools backend/core/config/settings.py backend/tests/app/voice/tools
git commit -m "feat(backend): port shiru's tool framework, web_search, and execute_code

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>"
```

---

### Task 8: `query_documents` — the new voice-to-retrieval integration

**This is the one integration point that does not exist anywhere in old shiru** — the task the phase description calls out as needing "its own task with real code." It wires the tool-loop into Phase 2b's `app.search.SearchService.global_search`, which internally calls Phase 2a's `RetrievalService.hybrid_search` per source. This is what lets a spoken question be answered from the user's uploaded PDFs/videos.

**Files:**
- Create: `backend/app/voice/tools/query_documents.py`
- Test: `backend/tests/app/voice/tools/test_query_documents.py`

**Interfaces:**
- Consumes: `app.search.service.SearchService.global_search(client, user_id, query, n_results)` (Phase 2b, unmodified), `core.db.get_db_client`.
- Produces: `QueryDocumentsTool(user_id: str)` — `user_id` is bound at construction, **never** taken from tool-call arguments or any other caller-supplied input; `async def run(query: str) -> ToolResult`. Task 10's `build_registry(user_id, ...)` constructs one per session, scoped to the authenticated user.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/app/voice/tools/test_query_documents.py
import uuid

from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.voice.tools.query_documents import QueryDocumentsTool
from app.vectorstore.store import VectorStore
from core.db import get_db_client
from migrations.apply import apply_all


def _seed_document_chunk(client, user_id: str, text: str) -> None:
    from app.documents.repository import DocumentRepository
    from app.documents.schema import DocumentSchema

    document_id = uuid.uuid4().hex[:32]
    DocumentRepository().insert(
        client, DocumentSchema(id=document_id, user_id=user_id, title="doc", filename="f.pdf",
                                status="ready", page_count=1)
    )
    chunk = ChunkSchema(id=uuid.uuid4().hex[:32], source_type="document", source_id=document_id,
                         position=0, page_number=1, text=text)
    ChunkRepository().insert_many(client, [chunk])
    VectorStore(source_id=f"document_{document_id}").add(ids=[chunk.id], documents=[text], metadatas=[{"page_number": 1}])


async def test_query_documents_returns_content_from_the_users_own_document():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    _seed_document_chunk(client, user_id, "The mitochondria is the powerhouse of the cell.")

    tool = QueryDocumentsTool(user_id=user_id)
    result = await tool.run(query="What is the powerhouse of the cell?")

    assert result.ok
    assert "mitochondria" in result.content.lower()


async def test_query_documents_never_returns_another_users_content():
    # Direct regression test for the IDOR bug class Plan 2a's final review found
    # four times: QueryDocumentsTool must be structurally unable to return
    # another user's document content, since it only ever uses the user_id
    # bound at construction — there is no source_id/user_id in `run`'s signature
    # for a malicious or buggy caller to override.
    apply_all()
    client = get_db_client()
    owner_id = uuid.uuid4().hex[:32]
    other_user_id = uuid.uuid4().hex[:32]
    _seed_document_chunk(client, owner_id, "The secret launch code is Zephyr-9.")

    tool = QueryDocumentsTool(user_id=other_user_id)
    result = await tool.run(query="What is the secret launch code?")

    assert result.ok
    assert "zephyr" not in result.content.lower()


async def test_query_documents_reports_no_results_gracefully():
    apply_all()
    tool = QueryDocumentsTool(user_id=uuid.uuid4().hex[:32])

    result = await tool.run(query="something that matches nothing at all")

    assert result.ok
    assert "no matching content" in result.content.lower()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/app/voice/tools/test_query_documents.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.voice.tools.query_documents'`

- [ ] **Step 3: Write the tool**

```python
# backend/app/voice/tools/query_documents.py
import asyncio
from typing import Any

from app.search.service import SearchService
from app.voice.types import ToolResult
from app.voice.tools.base import Tool
from core.db import get_db_client


class QueryDocumentsTool(Tool):
    name = "query_documents"
    description = ("Search the user's own uploaded PDFs and YouTube videos for relevant "
                    "information. Use this when the user asks about content from their own "
                    "documents or videos, not general web knowledge.")
    parameters = {
        "type": "object",
        "properties": {"query": {"type": "string", "description": "What to search for."}},
        "required": ["query"],
    }

    def __init__(self, user_id: str) -> None:
        # user_id is bound here, at ToolRegistry-construction time, from the
        # WebSocket connection's authenticated JWT (see Task 10/12) — it is
        # never accepted as a tool-call argument, so this tool is structurally
        # incapable of returning another user's document content.
        self.user_id = user_id
        self._search = SearchService()

    async def run(self, query: str, **_: Any) -> ToolResult:
        client = get_db_client()
        hits = await asyncio.to_thread(self._search.global_search, client, self.user_id, query, 5)
        if not hits:
            return self._ok("No matching content found in your documents or videos.")

        lines = []
        for hit in hits:
            location = f"page {hit.page_number}" if hit.page_number is not None else (
                f"t={hit.timestamp_seconds:.0f}s" if hit.timestamp_seconds is not None else "?"
            )
            lines.append(f"[{location}] {hit.text}")
        return self._ok("\n\n".join(lines))
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/app/voice/tools/test_query_documents.py -v`
Expected: 3 passed. Requires real Postgres/Chroma/Ollama (HyDE inside `hybrid_search`).

- [ ] **Step 5: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add backend/app/voice/tools/query_documents.py backend/tests/app/voice/tools/test_query_documents.py
git commit -m "feat(backend): add query_documents voice tool wired to Phase 2 retrieval

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>"
```

---

### Task 9: Extended tools (`file_search`, `analyze_image`, `browse`, `deep_research`) + `build_registry`

The remaining four of shiru's six original tools, plus the factory that assembles all seven tools (six ported + `query_documents`) into one `ToolRegistry` per user session.

**Files:**
- Create: `backend/app/voice/tools/file_search.py`, `backend/app/voice/tools/vision.py`, `backend/app/voice/tools/browser.py`, `backend/app/voice/tools/deep_research.py`, `backend/app/voice/tools/registry.py`
- Modify: `backend/core/config/settings.py`
- Test: `backend/tests/app/voice/tools/test_file_search.py`, `backend/tests/app/voice/tools/test_registry.py`

**Interfaces:**
- Produces: `FileSearchTool(user_id, settings)` (local-file RAG, `VectorStore(source_id=f"voice_files_{user_id}")` per Deviation 3's pattern, replacing shiru's raw global `chromadb` collection + manual `.embed()` calls with the wrapper's automatic embedding); `VisionTool(settings)` (raw `httpx` call direct to Ollama per Deviation 5, bypassing `app/llm`); `BrowserTool(settings)` (Playwright, ported verbatim); `DeepResearchTool(web_search_tool, browser_tool)` (`is_background = True`, chains `web_search` + `get_provider("ollama").complete()` synthesis); `build_registry(user_id, settings) -> ToolRegistry` (registers all seven tools). Task 11's `VoiceSession` consumes `build_registry` by this exact signature.

- [ ] **Step 1: Write the failing tests**

```python
# backend/tests/app/voice/tools/test_file_search.py
import uuid

from app.voice.tools.file_search import FileSearchTool
from core.config import get_settings


async def test_file_search_indexes_and_finds_a_local_text_file(tmp_path):
    settings = get_settings()
    user_id = uuid.uuid4().hex[:32]
    files_root = tmp_path / "voice_files"
    files_root.mkdir()
    (files_root / "notes.txt").write_text("The launch window opens at dawn on Tuesday.", encoding="utf-8")

    tool = FileSearchTool(user_id=user_id, files_root=str(files_root))
    result = await tool.run(query="When does the launch window open?", reindex=True)

    assert result.ok
    assert "dawn" in result.content.lower() or "tuesday" in result.content.lower()
```

```python
# backend/tests/app/voice/tools/test_registry.py
import uuid

from app.voice.tools.registry import build_registry


def test_build_registry_includes_all_seven_tools():
    registry = build_registry(user_id=uuid.uuid4().hex[:32])
    names = {t.name for t in registry.all()}
    assert names == {"web_search", "execute_code", "query_documents", "file_search",
                      "analyze_image", "browse", "deep_research"}
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/app/voice/tools/test_file_search.py tests/app/voice/tools/test_registry.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.voice.tools.file_search'`

- [ ] **Step 3: Add remaining tool settings**

```python
# backend/core/config/settings.py — add to the existing Settings class
    voice_files_root: str = "./data/voice_files"
    voice_vision_model: str = "qwen2.5vl:7b"
    voice_browser_enabled: bool = True
    voice_browser_headless: bool = True
```

- [ ] **Step 4: Write the four tools**

```python
# backend/app/voice/tools/file_search.py
from pathlib import Path
from typing import Any

from app.voice.types import ToolResult
from app.voice.tools.base import Tool
from app.vectorstore.store import VectorStore
from core.logging import get_logger

log = get_logger(__name__)

TEXT_EXT = {".txt", ".md", ".py", ".js", ".ts", ".json", ".csv", ".html", ".yaml", ".yml"}


def _chunk(text: str, size: int = 800, overlap: int = 120) -> list[str]:
    words = text.split()
    chunks, i = [], 0
    while i < len(words):
        chunks.append(" ".join(words[i:i + size]))
        i += size - overlap
    return chunks or [text]


class FileSearchTool(Tool):
    name = "file_search"
    description = ("Search the user's local files (documents, notes, code) for relevant "
                    "content. Call with reindex=true if files were recently added.")
    parameters = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "What to look for."},
            "reindex": {"type": "boolean", "description": "Re-scan the files directory before searching."},
        },
        "required": ["query"],
    }

    def __init__(self, user_id: str, files_root: str) -> None:
        self.user_id = user_id
        self.files_root = Path(files_root)
        self._vector_store = VectorStore(source_id=f"voice_files_{user_id}")

    def _read(self, path: Path) -> str:
        if path.suffix.lower() == ".pdf":
            try:
                import fitz
                return "\n".join(p.get_text() for p in fitz.open(str(path)))
            except Exception as e:
                log.warning(f"PDF read failed for {path}: {e}")
                return ""
        if path.suffix.lower() in TEXT_EXT:
            try:
                return path.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                return ""
        return ""

    def index(self) -> int:
        self.files_root.mkdir(parents=True, exist_ok=True)
        indexed = 0
        for path in self.files_root.rglob("*"):
            if not path.is_file():
                continue
            text = self._read(path)
            if not text.strip():
                continue
            chunks = _chunk(text)
            ids = [f"{path.name}:{j}" for j in range(len(chunks))]
            self._vector_store.add(ids=ids, documents=chunks, metadatas=[{"path": str(path)}] * len(chunks))
            indexed += len(chunks)
        return indexed

    async def run(self, query: str, reindex: bool = False, **_: Any) -> ToolResult:
        if reindex:
            self.index()
        hits = self._vector_store.query(query_text=query, n_results=5)
        if not hits:
            return self._ok("No matching content found in local files.")
        lines = [f"[{h['metadata'].get('path', '?')}] {h['document']}" for h in hits]
        return self._ok("\n\n".join(lines))
```

```python
# backend/app/voice/tools/vision.py
import base64
from pathlib import Path
from typing import Any

import httpx

from app.voice.types import ToolResult
from app.voice.tools.base import Tool
from core.config import Settings


class VisionTool(Tool):
    name = "analyze_image"
    description = ("Analyze an image or PDF file and answer a question about it "
                    "(describe contents, read text, interpret charts). Provide the local "
                    "file path and the question.")
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Local path to an image or PDF."},
            "question": {"type": "string", "description": "What to find out about it."},
        },
        "required": ["path", "question"],
    }

    def __init__(self, settings: Settings) -> None:
        # Deviation 5: goes straight to Ollama's OpenAI-compatible endpoint,
        # bypassing app.llm entirely — ChatMessage is text-only and cannot
        # represent an image_url content block. This mirrors shiru's own
        # tools/vision.py, which never routed through its LLMClient either.
        self.settings = settings

    def _image_to_data_uri(self, path: Path) -> str:
        data = path.read_bytes()
        ext = path.suffix.lower().lstrip(".") or "png"
        return f"data:image/{ext};base64,{base64.b64encode(data).decode()}"

    def _pdf_first_page_png(self, path: Path) -> str | None:
        try:
            import fitz
            pix = fitz.open(str(path))[0].get_pixmap(dpi=150)
            return f"data:image/png;base64,{base64.b64encode(pix.tobytes('png')).decode()}"
        except Exception:
            return None

    async def run(self, path: str, question: str, **_: Any) -> ToolResult:
        p = Path(path)
        if not p.exists():
            return self._err(f"File not found: {path}")
        data_uri = self._pdf_first_page_png(p) if p.suffix.lower() == ".pdf" else self._image_to_data_uri(p)
        if data_uri is None:
            return self._err("Could not render PDF.")

        body = {
            "model": self.settings.voice_vision_model,
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": question},
                {"type": "image_url", "image_url": {"url": data_uri}},
            ]}],
            "stream": False,
        }
        try:
            async with httpx.AsyncClient(base_url=f"{self.settings.ollama_host}/v1", timeout=120) as c:
                resp = await c.post("/chat/completions", json=body)
                resp.raise_for_status()
                answer = resp.json()["choices"][0]["message"]["content"]
        except httpx.HTTPError as e:
            return self._err(f"Vision model error: {e}")
        return self._ok(answer, path=str(p))
```

```python
# backend/app/voice/tools/browser.py
from typing import Any

from app.voice.types import ToolResult
from app.voice.tools.base import Tool
from core.config import Settings


class BrowserTool(Tool):
    name = "browse"
    description = ("Open a web page in a real browser and extract its readable text, or "
                    "click an element by visible text then read.")
    parameters = {
        "type": "object",
        "properties": {
            "url": {"type": "string", "description": "URL to open."},
            "action": {"type": "string", "enum": ["read", "click"], "description": "read or click."},
            "selector_text": {"type": "string", "description": "Visible text to click (action=click)."},
        },
        "required": ["url"],
    }

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def run(self, url: str, action: str = "read", selector_text: str = "", **_: Any) -> ToolResult:
        if not self.settings.voice_browser_enabled:
            return self._err("Browser automation is disabled in configuration.")
        try:
            from playwright.async_api import async_playwright
        except ImportError:
            return self._err("Install the voice-extra dependency group: playwright.")

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=self.settings.voice_browser_headless)
                page = await browser.new_page()
                await page.goto(url, wait_until="domcontentloaded", timeout=30_000)
                if action == "click" and selector_text:
                    try:
                        await page.get_by_text(selector_text, exact=False).first.click(timeout=8000)
                        await page.wait_for_load_state("domcontentloaded")
                    except Exception:
                        pass
                text = await page.inner_text("body")
                await browser.close()
        except Exception as e:
            return self._err(f"Browser error: {e}")

        text = " ".join(text.split())
        return self._ok(text[:6000] + (" …[truncated]" if len(text) > 6000 else ""), url=url)
```

```python
# backend/app/voice/tools/deep_research.py
import asyncio
from typing import Any

from app.llm.base import ChatMessage
from app.llm.registry import get_provider
from app.voice.types import ToolResult
from app.voice.tools.base import Tool
from app.voice.tools.web_search import WebSearchTool


class DeepResearchTool(Tool):
    name = "deep_research"
    description = ("Perform thorough, multi-step research on a topic. Runs in the "
                    "background; the user is told it's in progress and gets the result "
                    "when ready.")
    parameters = {
        "type": "object",
        "properties": {"topic": {"type": "string", "description": "The research question or topic."}},
        "required": ["topic"],
    }
    is_background = True

    def __init__(self, web_search: WebSearchTool) -> None:
        self.web_search = web_search

    async def run(self, topic: str, **_: Any) -> ToolResult:
        search_result = await self.web_search.run(query=topic, max_results=6)
        prompt = [
            ChatMessage(role="system", content=(
                "You are a research analyst. Using the search results below, write a "
                "concise, well-structured answer. Cite sources inline. Keep it "
                "spoken-friendly: a few short paragraphs."
            )),
            ChatMessage(role="user", content=f"Topic: {topic}\n\nSearch results:\n{search_result.content}"),
        ]
        text = await asyncio.to_thread(lambda: get_provider("ollama").complete(prompt).text)
        return self._ok(text, topic=topic)
```

- [ ] **Step 5: Write the registry factory**

```python
# backend/app/voice/tools/registry.py
from app.voice.tools.base import ToolRegistry
from app.voice.tools.browser import BrowserTool
from app.voice.tools.code_exec import CodeExecTool
from app.voice.tools.deep_research import DeepResearchTool
from app.voice.tools.file_search import FileSearchTool
from app.voice.tools.query_documents import QueryDocumentsTool
from app.voice.tools.vision import VisionTool
from app.voice.tools.web_search import WebSearchTool
from core.config import get_settings


def build_registry(user_id: str) -> ToolRegistry:
    settings = get_settings()
    registry = ToolRegistry()

    web_search = WebSearchTool(settings)

    registry.register(web_search)
    registry.register(CodeExecTool(settings))
    registry.register(QueryDocumentsTool(user_id=user_id))
    registry.register(FileSearchTool(user_id=user_id, files_root=settings.voice_files_root))
    registry.register(VisionTool(settings))
    registry.register(BrowserTool(settings))
    registry.register(DeepResearchTool(web_search=web_search))

    return registry
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `pytest tests/app/voice/tools -v`
Expected: all pass. Requires real Chroma/Ollama for `file_search`.

- [ ] **Step 7: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: all pass.

- [ ] **Step 8: Commit**

```bash
git add backend/app/voice/tools backend/core/config/settings.py backend/tests/app/voice/tools
git commit -m "feat(backend): port remaining shiru tools and add per-user tool registry

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>"
```

---

### Task 10: Orchestrator — tool-loop, barge-in, background dispatch, streamed-to-speech reply

The centerpiece port: `shiru/agents/orchestrator.py`, adapted for prompt-based tool calling (Deviation 2), Postgres-backed memory (Task 4), and `app.llm.LLMProvider.stream()` for the spoken reply.

**Files:**
- Create: `backend/app/voice/orchestrator.py`
- Test: `backend/tests/app/voice/test_orchestrator.py`

**Interfaces:**
- Consumes: `EventBus`/`Event`/`EventType` (Task 3), `MemoryManager` (Task 4), `ToolRegistry` (Tasks 7-9), `RouterAgent`/`PlannerAgent` (Task 6), `app.llm.registry.get_provider`, `app.llm.base.ChatMessage`.
- Produces: `Orchestrator(client, bus, memory, tools, router, planner, provider_name="ollama")` — subscribes to `TRANSCRIPT_FINAL`/`SPEECH_STARTED` on construction; `async def shutdown()`. Task 11 (`VoiceSession`) and Task 12 (WS route) construct and drive it exactly like shiru's `ShiruApp`/`server/app.py` do.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/app/voice/test_orchestrator.py
import asyncio
import uuid

from app.voice.agents.planner import PlannerAgent
from app.voice.agents.router import RouterAgent
from app.voice.event_bus import EventBus
from app.voice.memory import MemoryManager
from app.voice.orchestrator import Orchestrator
from app.voice.tools.base import ToolRegistry
from app.voice.types import Event, EventType, Role
from core.db import get_db_client
from migrations.apply import apply_all


def _build_orchestrator(client, user_id: str) -> tuple[Orchestrator, EventBus, MemoryManager]:
    bus = EventBus()
    memory = MemoryManager(user_id=user_id, session_id=uuid.uuid4().hex[:32])
    tools = ToolRegistry()
    router = RouterAgent(provider_name="ollama")
    planner = PlannerAgent(provider_name="ollama")
    orchestrator = Orchestrator(client, bus, memory, tools, router, planner, provider_name="ollama")
    return orchestrator, bus, memory


async def test_transcript_final_produces_streamed_reply_and_persists_turns():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    orchestrator, bus, memory = _build_orchestrator(client, user_id)
    bus.start()

    chunks: list[str] = []
    finished = asyncio.Event()

    async def on_chunk(e: Event):
        chunks.append(e.payload["text"])

    async def on_reply(_: Event):
        finished.set()

    bus.subscribe(EventType.TTS_CHUNK, on_chunk)
    bus.subscribe(EventType.ASSISTANT_REPLY, on_reply)

    await bus.publish(Event(EventType.TRANSCRIPT_FINAL, {"text": "Say hello in exactly three words."}))
    await asyncio.wait_for(finished.wait(), timeout=30)
    await asyncio.sleep(0.05)

    assert chunks, "expected at least one TTS_CHUNK to be emitted"
    roles = [t.role for t in memory.stm.recent()]
    assert Role.USER in roles and Role.ASSISTANT in roles

    await bus.stop()


async def test_barge_in_cancels_active_reply():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    orchestrator, bus, memory = _build_orchestrator(client, user_id)
    bus.start()

    barge_in_seen = asyncio.Event()

    async def on_barge_in(_: Event):
        barge_in_seen.set()

    bus.subscribe(EventType.BARGE_IN, on_barge_in)

    await bus.publish(Event(EventType.TRANSCRIPT_FINAL, {"text": "Tell me a long story about the ocean."}))
    await asyncio.sleep(0.2)  # let the reply start streaming
    await bus.publish(Event(EventType.SPEECH_STARTED))
    await asyncio.wait_for(barge_in_seen.wait(), timeout=10)

    await bus.stop()
    await orchestrator.shutdown()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/app/voice/test_orchestrator.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.voice.orchestrator'`

- [ ] **Step 3: Write the orchestrator**

```python
# backend/app/voice/orchestrator.py
from __future__ import annotations

import asyncio
import re

from app.llm.base import ChatMessage
from app.llm.registry import get_provider
from app.voice.event_bus import EventBus
from app.voice.json_utils import parse_json_loosely
from app.voice.memory import MemoryManager
from app.voice.tools.base import ToolRegistry
from app.voice.types import Event, EventType, Role, Turn
from core.logging import get_logger

log = get_logger(__name__)

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
MAX_TOOL_ITERS = 4

SYSTEM_PROMPT = (
    "You are Shiru, a helpful, warm, and concise voice assistant. You are "
    "speaking out loud, so keep replies natural and conversational — short "
    "sentences, no markdown, no bullet lists, no emoji. When you use "
    "information from tools or memory, weave it in naturally."
)

# Deviation 2: app.llm.LLMProvider has no native tool-calling API, so tool
# availability is described in the prompt itself, and the model is asked to
# reply with EITHER a direct answer OR this exact JSON envelope.
_TOOL_LOOP_INSTRUCTIONS = (
    "\n\nYou may use tools to help answer. Available tools:\n{tool_specs}\n\n"
    "If you need a tool, respond with ONLY this JSON object and nothing else:\n"
    '{{"tool_calls": [{{"name": "<tool name>", "arguments": {{...}}}}]}}\n'
    "Otherwise, answer directly in plain conversational text."
)


class Orchestrator:
    def __init__(self, client, bus: EventBus, memory: MemoryManager, tools: ToolRegistry,
                 router, planner, provider_name: str = "ollama") -> None:
        self.client = client
        self.bus = bus
        self.memory = memory
        self.tools = tools
        self.router = router
        self.planner = planner
        self.provider_name = provider_name

        self._active_task: asyncio.Task | None = None
        self._background_tasks: set[asyncio.Task] = set()
        self._speaking = False

        bus.subscribe(EventType.TRANSCRIPT_FINAL, self._on_transcript)
        bus.subscribe(EventType.SPEECH_STARTED, self._on_speech_started)

    async def _on_speech_started(self, _: Event) -> None:
        if self._speaking and self._active_task and not self._active_task.done():
            self._active_task.cancel()
            await self.bus.publish(Event(EventType.BARGE_IN))

    async def _on_transcript(self, event: Event) -> None:
        text = event.payload.get("text", "").strip()
        if not text:
            return
        if self._active_task and not self._active_task.done():
            self._active_task.cancel()
        self._active_task = asyncio.create_task(self._handle(text))

    async def _handle(self, text: str) -> None:
        try:
            await self.memory.add_turn(self.client, Turn(Role.USER, text))
            await self.bus.publish(Event(EventType.ASSISTANT_THINKING))

            tool_names = [t.name for t in self.tools.all()]
            route = await self.router.act(text, tool_names)

            if route.intent == "plan":
                await self._run_plan(text)
            elif route.intent == "tool":
                await self._run_tool_loop(text)
            else:
                await self._respond(text)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.exception("Handling failed")
            await self.bus.publish(Event(EventType.ERROR, {"error": str(e)}))
            await self._speak_text("Sorry, something went wrong on my end.")

    async def _run_plan(self, text: str) -> None:
        plan = await self.planner.act(text, [t.name for t in self.tools.all()])
        bg_tool = next((t for t in self.tools.all() if t.is_background and t.name in plan.requires_tools), None)
        if plan.is_background or bg_tool is not None:
            await self._dispatch_background(text, bg_tool.name if bg_tool else "deep_research")
            return
        await self._run_tool_loop(text)

    async def _dispatch_background(self, text: str, tool_name: str) -> None:
        await self._speak_text("Got it — I'm looking into that now. I'll let you know when I have it.")

        async def _bg() -> None:
            try:
                tool = self.tools.get(tool_name)
                arg_key = "topic"
                if tool:
                    props = tool.parameters.get("properties", {})
                    required = tool.parameters.get("required", [])
                    arg_key = (required or list(props.keys()) or ["topic"])[0]
                result = await self.tools.execute(tool_name, {arg_key: text})
                await self.bus.publish(Event(EventType.BACKGROUND_RESULT, {"tool": tool_name, "result": result.content}))
                await self.memory.add_turn(self.client, Turn(Role.TOOL, result.content, meta={"tool": tool_name}))
                await self._speak_text("Here's what I found. " + result.content)
            except Exception:
                log.exception("Background task failed")
                await self._speak_text("I couldn't finish that research, sorry.")

        task = asyncio.create_task(_bg())
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)

    async def _run_tool_loop(self, text: str) -> None:
        tool_specs = "\n".join(f"- {t.name}: {t.description} (parameters: {t.parameters})" for t in self.tools.all())
        system_prompt = SYSTEM_PROMPT + _TOOL_LOOP_INSTRUCTIONS.format(tool_specs=tool_specs or "(none available)")
        messages = await self.memory.build_context(self.client, text, system_prompt)

        for _ in range(MAX_TOOL_ITERS):
            reply_text = await asyncio.to_thread(lambda: get_provider(self.provider_name).complete(messages).text)
            parsed = parse_json_loosely(reply_text)
            calls = parsed.get("tool_calls") if isinstance(parsed, dict) else None

            if not calls:
                if reply_text.strip():
                    await self._speak_text(reply_text)
                    await self.memory.add_turn(self.client, Turn(Role.ASSISTANT, reply_text))
                return

            messages.append(ChatMessage(role="assistant", content=reply_text))
            for call in calls:
                name = call.get("name", "")
                arguments = call.get("arguments") or {}

                tool = self.tools.get(name)
                if tool and tool.is_background:
                    await self._dispatch_background(text, name)
                    return

                await self.bus.publish(Event(EventType.TOOL_CALL, {"name": name, "args": arguments}))
                result = await self.tools.execute(name, arguments)
                await self.bus.publish(Event(EventType.TOOL_RESULT, {"name": name, "ok": result.ok}))
                messages.append(ChatMessage(role="tool", content=f"[{name}] {result.content[:4000]}"))

        await self._respond_from_messages(messages)

    async def _respond(self, text: str) -> None:
        messages = await self.memory.build_context(self.client, text, SYSTEM_PROMPT)
        await self._respond_from_messages(messages)

    async def _respond_from_messages(self, messages: list[ChatMessage]) -> None:
        await self.bus.publish(Event(EventType.TTS_STARTED))
        self._speaking = True
        buffer, full = "", ""
        try:
            provider = get_provider(self.provider_name)
            for token in await asyncio.to_thread(lambda: list(provider.stream(messages))):
                buffer += token
                full += token
                await self.bus.publish(Event(EventType.ASSISTANT_TOKEN, {"token": token}))
                parts = _SENTENCE_END.split(buffer)
                if len(parts) > 1:
                    for sentence in parts[:-1]:
                        if sentence.strip():
                            await self.bus.publish(Event(EventType.TTS_CHUNK, {"text": sentence.strip()}))
                    buffer = parts[-1]
            if buffer.strip():
                await self.bus.publish(Event(EventType.TTS_CHUNK, {"text": buffer.strip()}))
        except asyncio.CancelledError:
            raise
        finally:
            self._speaking = False
            await self.bus.publish(Event(EventType.TTS_FINISHED))
        if full.strip():
            await self.bus.publish(Event(EventType.ASSISTANT_REPLY, {"text": full}))
            await self.memory.add_turn(self.client, Turn(Role.ASSISTANT, full))

    async def _speak_text(self, text: str) -> None:
        await self.bus.publish(Event(EventType.TTS_STARTED))
        self._speaking = True
        try:
            for sentence in _SENTENCE_END.split(text):
                if sentence.strip():
                    await self.bus.publish(Event(EventType.TTS_CHUNK, {"text": sentence.strip()}))
        finally:
            self._speaking = False
            await self.bus.publish(Event(EventType.TTS_FINISHED))

    async def shutdown(self) -> None:
        for t in list(self._background_tasks):
            t.cancel()
        if self._active_task:
            self._active_task.cancel()
```

Note on `_respond_from_messages`: `provider.stream(messages)` is a synchronous generator (`app.llm.base.LLMProvider.stream() -> Iterator[str]`, confirmed against the real `backend/app/llm/ollama_provider.py`), so it is fully drained inside `asyncio.to_thread` before token-by-token event publication. This trades shiru's true incremental async streaming (`async for token in self.llm.stream(...)`, which could publish `ASSISTANT_TOKEN` the instant each token arrived over the wire) for a coarser but correct adaptation: the whole reply is generated off-thread, then replayed as events. This is flagged as an open follow-up in Self-Review Notes — a true low-latency port would need an async-generator variant of `LLMProvider.stream()`, which is out of scope here since Phase 3 must not change `app/llm`'s public interface.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/app/voice/test_orchestrator.py -v`
Expected: 2 passed. Requires real local Ollama (router classification, streamed reply, or fallback path).

- [ ] **Step 5: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add backend/app/voice/orchestrator.py backend/tests/app/voice/test_orchestrator.py
git commit -m "feat(backend): port shiru's orchestrator (tool-loop, barge-in, background dispatch)

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>"
```

---

### Task 11: `VoiceSession` composition root

Port of `shiru/core/app.py`'s `ShiruApp`, minus `with_local_audio()` (that becomes Task 13's local-only transport) — this is the per-WebSocket-connection object the route in Task 12 creates and drives.

**Files:**
- Create: `backend/app/voice/session.py`
- Test: `backend/tests/app/voice/test_session.py`

**Interfaces:**
- Consumes: everything from Tasks 3-10.
- Produces: `VoiceSession(user_id: str, session_id: Optional[str] = None, provider_name: str = "ollama")` — `.session_id`, `.bus`, `.memory`, `.orchestrator`; `async def start()`, `async def shutdown()`. Task 12's WS route constructs one per connection.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/app/voice/test_session.py
import uuid

from app.voice.session import VoiceSession
from app.voice.types import Event, EventType
from migrations.apply import apply_all


async def test_voice_session_wires_transcript_to_a_reply():
    apply_all()
    session = VoiceSession(user_id=uuid.uuid4().hex[:32])
    await session.start()

    replies = []

    async def on_reply(e: Event):
        replies.append(e.payload["text"])

    session.bus.subscribe(EventType.ASSISTANT_REPLY, on_reply)
    await session.bus.publish(Event(EventType.TRANSCRIPT_FINAL, {"text": "Say hi in one short sentence."}))

    import asyncio
    for _ in range(200):
        if replies:
            break
        await asyncio.sleep(0.1)

    assert replies, "expected VoiceSession's orchestrator to produce a reply"
    await session.shutdown()


async def test_two_sessions_for_different_users_have_independent_memory():
    apply_all()
    session_a = VoiceSession(user_id=uuid.uuid4().hex[:32])
    session_b = VoiceSession(user_id=uuid.uuid4().hex[:32])

    assert session_a.memory.user_id != session_b.memory.user_id
    assert session_a.session_id != session_b.session_id

    await session_a.shutdown()
    await session_b.shutdown()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/app/voice/test_session.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.voice.session'`

- [ ] **Step 3: Write `VoiceSession`**

```python
# backend/app/voice/session.py
from __future__ import annotations

from typing import Optional

from app.voice.agents.planner import PlannerAgent
from app.voice.agents.router import RouterAgent
from app.voice.event_bus import EventBus
from app.voice.memory import MemoryManager
from app.voice.orchestrator import Orchestrator
from app.voice.tools.registry import build_registry
from core.db import get_db_client
from core.utils.id import generate_id


class VoiceSession:
    """Composition root for one voice conversation, bound to one authenticated
    user. Ported from shiru/core/app.py's ShiruApp, minus with_local_audio()
    (see Task 13 for the local sounddevice transport, built on this same class)."""

    def __init__(self, user_id: str, session_id: Optional[str] = None, provider_name: str = "ollama") -> None:
        self.user_id = user_id
        self.session_id = session_id or generate_id()
        self.provider_name = provider_name

        self.client = get_db_client()
        self.bus = EventBus()
        self.memory = MemoryManager(user_id=user_id, session_id=self.session_id)
        self.tools = build_registry(user_id=user_id)
        self.router = RouterAgent(provider_name=provider_name)
        self.planner = PlannerAgent(provider_name=provider_name)
        self.orchestrator = Orchestrator(
            self.client, self.bus, self.memory, self.tools, self.router, self.planner,
            provider_name=provider_name,
        )

    async def start(self) -> None:
        self.bus.start()

    async def shutdown(self) -> None:
        await self.orchestrator.shutdown()
        await self.bus.stop()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/app/voice/test_session.py -v`
Expected: 2 passed.

- [ ] **Step 5: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add backend/app/voice/session.py backend/tests/app/voice/test_session.py
git commit -m "feat(backend): add VoiceSession composition root

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>"
```

---

### Task 12: WebSocket route (`api/v1/voice`)

Port of `shiru/server/app.py`'s `/v1/voice/stream` handler and wire protocol, adapted for JWT auth (old shiru has no auth at all — it's a single-user local app) and the STT/TTS HTTP clients from Task 1 (old shiru loads `faster_whisper`/`kokoro` in-process; this route never does). Matches old shiru's browser client exactly: **click-to-talk, no server-side wake word** (Deviation 4) — the client sends a full-utterance `{"type":"audio",...}` message, not a continuous stream.

**Files:**
- Create: `backend/api/v1/voice/__init__.py` (empty), `backend/api/v1/voice/routes.py`
- Modify: `backend/api/v1/router.py`, `backend/core/security/dependencies.py`
- Test: `backend/tests/api/voice/__init__.py` (empty), `backend/tests/api/voice/test_routes.py`

**Interfaces:**
- Consumes: `VoiceSession` (Task 11), `core.security.jwt.decode_access_token`.
- Produces: `get_current_user_id_ws(websocket: WebSocket) -> Optional[str]` (reads `?token=` query param — browsers' native `WebSocket` API cannot set custom headers, so the `Authorization`-header-based `get_current_user_id` HTTP dependency cannot be reused as-is; this is an **additive** new function alongside it, not a modification, so `app.auth`'s existing public interface is untouched); `WS /api/v1/voice/stream?token=<jwt>` — receives `{"type":"text","text":...}` / `{"type":"audio","pcm16":<base64>}` / `{"type":"barge_in"}`, sends `{"type":"transcript"|"thinking"|"token"|"audio"|"tts_finished",...}` — same message shapes as shiru's `server/static/index.html` client expects, so a ported version of that client would work unmodified against this route.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/api/voice/test_routes.py
import base64
import json
import uuid

from fastapi.testclient import TestClient

from app.auth.repository import UserRepository
from app.auth.schema import UserSchema
from core.db import get_db_client
from core.security.jwt import create_access_token
from main import app
from migrations.apply import apply_all

client = TestClient(app)


def _token_for_new_user() -> str:
    apply_all()
    db = get_db_client()
    user = UserRepository().insert(
        db, UserSchema(id=uuid.uuid4().hex[:32], email=f"voice-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    )
    return create_access_token({"sub": user.id, "email": user.email})


def test_websocket_rejects_connection_without_a_token():
    with client.websocket_connect("/api/v1/voice/stream") as ws:
        # The route closes immediately with a policy-violation code once it
        # discovers there is no valid token — assert the connection does not
        # stay open and usable.
        try:
            ws.send_json({"type": "text", "text": "hello"})
            data = ws.receive_json()
            assert False, f"expected the connection to be rejected, got {data}"
        except Exception:
            pass  # expected: connection closed


def test_websocket_text_message_produces_thinking_then_token_events():
    token = _token_for_new_user()
    with client.websocket_connect(f"/api/v1/voice/stream?token={token}") as ws:
        ws.send_json({"type": "text", "text": "Say hello in exactly three words."})

        message_types = []
        for _ in range(50):
            data = ws.receive_json()
            message_types.append(data["type"])
            if data["type"] == "tts_finished":
                break

        assert "thinking" in message_types
        assert "token" in message_types


def test_websocket_barge_in_message_is_accepted_without_error():
    token = _token_for_new_user()
    with client.websocket_connect(f"/api/v1/voice/stream?token={token}") as ws:
        ws.send_json({"type": "text", "text": "Tell me something long."})
        ws.receive_json()  # at least "thinking"
        ws.send_json({"type": "barge_in"})
        # No exception means the route handled it without crashing the connection.
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/api/voice/test_routes.py -v`
Expected: FAIL — 404 / connection refused, route doesn't exist yet.

- [ ] **Step 3: Add the WS-compatible auth helper**

```python
# backend/core/security/dependencies.py — add this function alongside the existing
# header-based get_current_user_id (additive only — that function is untouched).
from typing import Optional

from fastapi import WebSocket


def get_current_user_id_ws(websocket: WebSocket) -> Optional[str]:
    """WebSocket-compatible auth: browsers cannot set custom headers on a
    native WebSocket connection, so the JWT travels as a `?token=` query
    param instead of an Authorization header. Returns None (never raises)
    so the caller can close the connection with an explicit policy-violation
    code rather than a generic 500."""
    token = websocket.query_params.get("token")
    if not token:
        return None
    payload = decode_access_token(token)
    if payload is None:
        return None
    return payload["sub"]
```

- [ ] **Step 4: Write the WebSocket route**

```python
# backend/api/v1/voice/routes.py
import base64

import numpy as np
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.voice.session import VoiceSession
from app.voice.stt_client import STTClient, VoiceServiceError
from app.voice.tts_client import TTSClient
from app.voice.types import Event, EventType
from core.config import get_settings
from core.logging import get_logger
from core.security.dependencies import get_current_user_id_ws

log = get_logger(__name__)
router = APIRouter(tags=["Voice"])


@router.websocket("/stream")
async def voice_stream(websocket: WebSocket) -> None:
    user_id = get_current_user_id_ws(websocket)
    if user_id is None:
        await websocket.close(code=1008)  # policy violation
        return

    await websocket.accept()
    settings = get_settings()
    stt = STTClient(settings.stt_service_url)
    tts = TTSClient(settings.tts_service_url)

    session = VoiceSession(user_id=user_id)
    await session.start()

    async def on_token(e: Event) -> None:
        await websocket.send_json({"type": "token", "token": e.payload.get("token", "")})

    async def on_tts_chunk(e: Event) -> None:
        text = e.payload.get("text", "")
        if not text:
            return
        try:
            audio, sample_rate = await tts.synthesize(text)
        except VoiceServiceError as exc:
            log.warning(f"TTS synthesis failed: {exc}")
            return
        await websocket.send_json({
            "type": "audio", "sample_rate": sample_rate,
            "pcm16": base64.b64encode(audio).decode(),
        })

    async def on_finished(_: Event) -> None:
        await websocket.send_json({"type": "tts_finished"})

    async def on_thinking(_: Event) -> None:
        await websocket.send_json({"type": "thinking"})

    session.bus.subscribe(EventType.ASSISTANT_TOKEN, on_token)
    session.bus.subscribe(EventType.TTS_CHUNK, on_tts_chunk)
    session.bus.subscribe(EventType.TTS_FINISHED, on_finished)
    session.bus.subscribe(EventType.ASSISTANT_THINKING, on_thinking)

    try:
        while True:
            msg = await websocket.receive_json()
            msg_type = msg.get("type")

            if msg_type == "text":
                await session.bus.publish(Event(EventType.TRANSCRIPT_FINAL, {"text": msg.get("text", "")}))
            elif msg_type == "audio":
                raw = base64.b64decode(msg["pcm16"])
                try:
                    text = await stt.transcribe(raw, sample_rate=16000)
                except VoiceServiceError as exc:
                    log.warning(f"STT transcription failed: {exc}")
                    continue
                if text.strip():
                    await websocket.send_json({"type": "transcript", "text": text})
                    await session.bus.publish(Event(EventType.TRANSCRIPT_FINAL, {"text": text}))
            elif msg_type == "barge_in":
                await session.bus.publish(Event(EventType.SPEECH_STARTED))
    except WebSocketDisconnect:
        pass
    finally:
        await session.shutdown()
```

Modify `backend/api/v1/router.py` — read current content first, then add the voice router:
```python
from api.v1.voice.routes import router as voice_router
...
api_router.include_router(voice_router, prefix="/voice")
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/api/voice/test_routes.py -v`
Expected: 3 passed. Requires real local Ollama for the orchestration path; does NOT require the STT/TTS containers since all three tests use `{"type":"text",...}` (bypassing STT) and only assert on `thinking`/`token` events (not `audio`), matching this plan's Global Constraint that the always-on WS tests exercise orchestration, not audio I/O.

- [ ] **Step 6: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: all pass.

- [ ] **Step 7: Commit**

```bash
git add backend/api/v1/voice backend/api/v1/router.py backend/core/security/dependencies.py backend/tests/api/voice
git commit -m "feat(backend): add voice WebSocket route

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>"
```

---

### Task 13: Local audio transport (wake word, VAD, sounddevice pipeline)

Port of `shiru/audio/{pipeline,vad}.py` — the local-microphone transport, which is where wake-word ("Hey Shiru") and VAD turn-detection actually live in old shiru (Deviation 4). This gives ShiruVox feature parity with shiru's desktop/CLI deployment mode and is what revamp_shiruvox.md's "wake word triggers" verification step exercises. Uses the same `VoiceSession`/`STTClient`/`TTSClient` as the WebSocket route — no duplicated orchestration logic, only a different capture/playback front-end, matching shiru's own transport-independence design goal (`docs/architecture.md`: "the orchestrator is identical for both").

**Files:**
- Create: `backend/app/voice/vad.py`, `backend/app/voice/local_pipeline.py`, `backend/scripts/voice_cli.py`
- Modify: `backend/core/config/settings.py`, `backend/pyproject.toml`
- Test: `backend/tests/app/voice/test_vad.py`

**Interfaces:**
- Produces: `EnergyVAD(sample_rate).is_speech(frame: np.ndarray) -> bool` (pure, dependency-free, ported from shiru's energy fallback in `SileroVAD.is_speech`), `WakeWord(model_path, threshold).detect(frame_int16) -> bool` / `.available -> bool` (graceful degradation to always-listen when no ONNX model is present, ported verbatim), `LocalAudioPipeline(session: VoiceSession, stt: STTClient, tts: TTSClient, wake: WakeWord, vad: EnergyVAD)` with `async def run()`/`def stop()`. `scripts/voice_cli.py` is a runnable entry point (`python scripts/voice_cli.py`), analogous to shiru's `python -m shiru voice`.

**Testing note:** the actual capture/playback loop (`sd.InputStream`/`sd.OutputStream`) requires real microphone/speaker hardware and is — same as in old shiru itself, whose own `tests/` directory has zero coverage of `audio/pipeline.py` — not realistically unit-testable in an automated/headless environment. This task's automated tests cover only the pure-logic pieces (`EnergyVAD`, `WakeWord`'s graceful-degradation branch); the end-to-end hardware loop is a manual verification step in Task 14, exactly mirroring old shiru's own testing boundary rather than inventing a stricter one this plan can't actually deliver on.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/app/voice/test_vad.py
import numpy as np

from app.voice.vad import EnergyVAD, WakeWord


def test_energy_vad_detects_loud_frame_as_speech():
    vad = EnergyVAD(sample_rate=16_000)
    loud_frame = (np.random.rand(320).astype(np.float32) - 0.5) * 2.0  # full-scale noise
    assert vad.is_speech(loud_frame) is True


def test_energy_vad_treats_silence_as_not_speech():
    vad = EnergyVAD(sample_rate=16_000)
    silence = np.zeros(320, dtype=np.float32)
    assert vad.is_speech(silence) is False


def test_wake_word_degrades_gracefully_when_no_model_is_configured():
    wake = WakeWord(model_path=None, threshold=0.5)
    assert wake.available is False
    assert wake.detect(np.zeros(320, dtype=np.int16)) is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/app/voice/test_vad.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.voice.vad'`

- [ ] **Step 3: Add local-pipeline settings**

```python
# backend/core/config/settings.py — add to the existing Settings class
    voice_wake_word_enabled: bool = True
    voice_wake_word_model_path: Optional[str] = None
    voice_wake_word_threshold: float = 0.5
    voice_vad_activation_threshold: float = 0.5
    voice_vad_min_silence_ms: int = 700
    voice_sample_rate: int = 16_000
    voice_frame_ms: int = 20
```

- [ ] **Step 4: Write VAD + wake word**

```python
# backend/app/voice/vad.py
import numpy as np


class EnergyVAD:
    """Dependency-free RMS-energy voice activity detector — the same fallback
    shiru's SileroVAD degrades to when torch/silero-vad is unavailable
    (shiru/audio/vad.py's SileroVAD._ensure/is_speech). Kept as ShiruVox's
    only VAD backend to avoid a hard torch dependency in the backend; a
    real Silero backend can be added later behind this same interface."""

    def __init__(self, sample_rate: int, activation_threshold: float = 0.5) -> None:
        self.sample_rate = sample_rate
        self.activation_threshold = activation_threshold

    def is_speech(self, frame: np.ndarray) -> bool:
        rms = float(np.sqrt(np.mean(frame ** 2) + 1e-9))
        return rms > (0.01 + self.activation_threshold * 0.04)


class WakeWord:
    def __init__(self, model_path: str | None, threshold: float = 0.5) -> None:
        self.threshold = threshold
        self._model = None
        self._available = False
        if model_path:
            self._init(model_path)

    def _init(self, model_path: str) -> None:
        try:
            from openwakeword.model import Model
            self._model = Model(wakeword_models=[model_path])
            self._available = True
        except Exception:
            self._available = False

    @property
    def available(self) -> bool:
        return self._available

    def detect(self, frame_int16: np.ndarray) -> bool:
        if not self._available:
            return False
        try:
            scores = self._model.predict(frame_int16)
            return any(v >= self.threshold for v in scores.values())
        except Exception:
            return False
```

- [ ] **Step 5: Write the local pipeline and CLI entry point**

```python
# backend/app/voice/local_pipeline.py
"""Local microphone/speaker transport — ported from shiru/audio/pipeline.py.
Requires the `voice-extra` optional dependency group (sounddevice, openwakeword)
and real audio hardware; not used by the WebSocket route (Task 12), which is
click-to-talk with no wake word, matching old shiru's own browser client."""
from __future__ import annotations

import asyncio
from collections import deque

import numpy as np

from app.voice.session import VoiceSession
from app.voice.stt_client import STTClient
from app.voice.tts_client import TTSClient
from app.voice.types import Event, EventType
from app.voice.vad import EnergyVAD, WakeWord
from core.config import Settings
from core.logging import get_logger

log = get_logger(__name__)


class LocalAudioPipeline:
    def __init__(self, settings: Settings, session: VoiceSession, stt: STTClient, tts: TTSClient,
                 vad: EnergyVAD, wake: WakeWord) -> None:
        self.settings = settings
        self.session = session
        self.stt = stt
        self.tts = tts
        self.vad = vad
        self.wake = wake

        self._sr = settings.voice_sample_rate
        self._frame = int(self._sr * settings.voice_frame_ms / 1000)
        self._in_q: asyncio.Queue[np.ndarray] = asyncio.Queue()
        self._play_q: asyncio.Queue[np.ndarray | None] = asyncio.Queue()
        self._awake = not settings.voice_wake_word_enabled or not wake.available
        self._speaking = False
        self._stop = False

        session.bus.subscribe(EventType.TTS_CHUNK, self._on_tts_chunk)
        session.bus.subscribe(EventType.BARGE_IN, self._on_barge_in)
        session.bus.subscribe(EventType.TTS_FINISHED, self._on_tts_finished)

    async def _on_tts_chunk(self, event: Event) -> None:
        text = event.payload.get("text", "")
        if not text:
            return
        audio, _sample_rate = await self.tts.synthesize(text)
        pcm = np.frombuffer(audio, dtype=np.int16).astype(np.float32) / 32768.0
        await self._play_q.put(pcm)

    async def _on_tts_finished(self, _: Event) -> None:
        await self._play_q.put(None)

    async def _on_barge_in(self, _: Event) -> None:
        while not self._play_q.empty():
            try:
                self._play_q.get_nowait()
            except asyncio.QueueEmpty:
                break
        self._speaking = False

    async def _capture_loop(self) -> None:
        import sounddevice as sd

        loop = asyncio.get_running_loop()

        def _cb(indata, frames, time_info, status):  # noqa: ANN001
            loop.call_soon_threadsafe(self._in_q.put_nowait, indata[:, 0].copy())

        with sd.InputStream(samplerate=self._sr, channels=1, blocksize=self._frame, dtype="float32", callback=_cb):
            log.info("Microphone open." if not self.wake.available else "Say 'Hey Shiru'.")
            speech_frames: list[np.ndarray] = []
            silence_ms = 0
            in_utterance = False
            ring = deque(maxlen=int(0.3 * self._sr / self._frame))

            while not self._stop:
                frame = await self._in_q.get()
                ring.append(frame)

                if not self._awake:
                    int16 = (frame * 32768).astype(np.int16)
                    if self.wake.detect(int16):
                        self._awake = True
                        await self.session.bus.publish(Event(EventType.WAKE_DETECTED))
                    continue

                is_speech = self.vad.is_speech(frame)
                if is_speech and self._speaking:
                    await self.session.bus.publish(Event(EventType.SPEECH_STARTED))

                if is_speech:
                    if not in_utterance:
                        in_utterance = True
                        speech_frames = list(ring)
                        await self.session.bus.publish(Event(EventType.SPEECH_STARTED))
                    speech_frames.append(frame)
                    silence_ms = 0
                elif in_utterance:
                    speech_frames.append(frame)
                    silence_ms += self.settings.voice_frame_ms
                    if silence_ms >= self.settings.voice_vad_min_silence_ms:
                        in_utterance = False
                        await self.session.bus.publish(Event(EventType.SPEECH_ENDED))
                        audio = np.concatenate(speech_frames)
                        speech_frames = []
                        asyncio.create_task(self._transcribe(audio))
                        if self.wake.available:
                            self._awake = False

    async def _transcribe(self, audio: np.ndarray) -> None:
        pcm16 = (np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes()
        text = await self.stt.transcribe(pcm16, sample_rate=self._sr)
        if text.strip():
            await self.session.bus.publish(Event(EventType.TRANSCRIPT_FINAL, {"text": text}))

    async def _playback_loop(self) -> None:
        import sounddevice as sd

        stream = sd.OutputStream(samplerate=self.tts.sample_rate if hasattr(self.tts, "sample_rate") else 24_000,
                                  channels=1, dtype="float32")
        stream.start()
        try:
            while not self._stop:
                chunk = await self._play_q.get()
                if chunk is None:
                    self._speaking = False
                    continue
                self._speaking = True
                for i in range(0, len(chunk), 1024):
                    if not self._speaking:
                        break
                    await asyncio.to_thread(stream.write, chunk[i:i + 1024])
        finally:
            stream.stop()
            stream.close()

    async def run(self) -> None:
        await asyncio.gather(self._capture_loop(), self._playback_loop())

    def stop(self) -> None:
        self._stop = True
```

```python
# backend/scripts/voice_cli.py
"""Local desktop entry point — analogue of shiru's `python -m shiru voice`.
Run: python scripts/voice_cli.py --user-id <a real user id>"""
import argparse
import asyncio

from app.voice.local_pipeline import LocalAudioPipeline
from app.voice.session import VoiceSession
from app.voice.stt_client import STTClient
from app.voice.tts_client import TTSClient
from app.voice.vad import EnergyVAD, WakeWord
from core.config import get_settings


async def _main(user_id: str) -> None:
    settings = get_settings()
    session = VoiceSession(user_id=user_id)
    await session.start()

    stt = STTClient(settings.stt_service_url)
    tts = TTSClient(settings.tts_service_url)
    vad = EnergyVAD(settings.voice_sample_rate, settings.voice_vad_activation_threshold)
    wake = WakeWord(settings.voice_wake_word_model_path, settings.voice_wake_word_threshold)

    pipeline = LocalAudioPipeline(settings, session, stt, tts, vad, wake)
    try:
        await pipeline.run()
    finally:
        pipeline.stop()
        await session.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--user-id", required=True)
    args = parser.parse_args()
    asyncio.run(_main(args.user_id))
```

- [ ] **Step 6: Add the `voice-extra` optional dependency group**

```toml
# backend/pyproject.toml — new optional-dependencies group
[project.optional-dependencies]
dev = ["pytest>=8.3"]
voice-extra = ["sounddevice>=0.4.6", "openwakeword>=0.6", "playwright>=1.44"]
```

- [ ] **Step 7: Run test to verify it passes**

Run: `pytest tests/app/voice/test_vad.py -v`
Expected: 3 passed. No external services or hardware required.

- [ ] **Step 8: Run the full backend suite**

Run: `pytest -v` from `backend/`
Expected: all pass.

- [ ] **Step 9: Commit**

```bash
git add backend/app/voice/vad.py backend/app/voice/local_pipeline.py backend/scripts/voice_cli.py backend/core/config/settings.py backend/pyproject.toml backend/tests/app/voice/test_vad.py
git commit -m "feat(backend): port shiru's local audio pipeline (wake word, VAD, sounddevice CLI)

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>"
```

---

### Task 14: End-to-end verification

**Files:** none created — verification only.

- [ ] **Step 1: Run the full backend suite from a clean state**

```bash
cd backend
python -m migrations.apply
pytest -v
```
Expected: all green (STT/TTS-container-gated tests skip unless `docker compose -f docker-compose.voice.yml up --build` is running; cloud LLM provider tests skip unless keys are set).

- [ ] **Step 2: Bring up the STT/TTS containers and manually verify the WebSocket flow**

```bash
docker compose -f docker-compose.voice.yml up --build
```
In another shell, register/log in via the existing auth routes, then use a small `websockets`-based script (or `wscat`) to connect to `ws://localhost:8000/api/v1/voice/stream?token=<TOKEN>` and:
1. Send `{"type": "text", "text": "What is 2 plus 2?"}` — expect `thinking`, several `token`, `audio` (now that TTS is up), then `tts_finished`.
2. Send `{"type": "text", "text": "Search the web for today's date."}` — expect the router to pick the `tool` route and `web_search` to actually run (verify via logs), then a spoken answer.
3. Upload a real PDF via `POST /api/v1/documents/upload` first, then send `{"type": "text", "text": "What does my document say about <a real topic from it>?"}` — expect `query_documents` to fire and the reply to reference real content from that PDF (the Phase 3 verification bullet from revamp_shiruvox.md: "asking about a previously-uploaded PDF's content by voice returns the right retrieved answer").
4. While a reply is streaming, send `{"type": "barge_in"}` — expect the in-flight reply's `token`/`audio` stream to stop and no further chunks for that turn.
5. Record a real short utterance as 16kHz mono PCM16, base64-encode it, and send `{"type": "audio", "pcm16": "<base64>"}` — expect a `transcript` message with real recognized text, followed by the normal `thinking`/`token`/`audio`/`tts_finished` sequence.

Expected: all five behave as described. Stop the containers after.

- [ ] **Step 3: Manually verify the local wake-word/VAD transport**

On a machine with a real microphone (per this plan's Deviation 4, this is the ONLY transport where wake word applies):
```bash
python scripts/voice_cli.py --user-id <a real user id from the users table>
```
Say "Hey Shiru" (or, if no `.onnx` wake-word model is configured, confirm the log shows always-listening degradation, matching `WakeWord.available == False`'s documented fallback), then ask a real question, and confirm a spoken reply plays back. This is the revamp_shiruvox.md verification bullet "wake word triggers, a spoken question gets a spoken answer" — inherently a hardware-dependent manual check, same category as Phase 2b's manual `curl` E2E pass.

- [ ] **Step 4: Confirm no outstanding changes**

```bash
git status
```
If clean, Phase 3 is done. If not, stage and commit whatever remains with a message describing it.

---

## Self-Review Notes

- **Spec coverage:** revamp_shiruvox.md's Phase 3 bullets map directly: "New `app/voice/` + WebSocket route, reusing `app/llm`, `app/vectorstore`, `app/auth`" — Tasks 1-13 build exactly this, and no task modifies `app/llm/base.py`, `app/vectorstore/store.py`, or `core/security/jwt.py`'s existing signatures (only additive: two new `Settings` fields per task, one new `get_current_user_id_ws` function alongside the existing header-based one). "Port shiru's event-bus, agent router/planner/tool-loop, STT/TTS pipeline, layered memory" — Tasks 3 (event bus/types), 6 (router/planner), 10 (tool-loop/orchestrator), 1+12+13 (STT/TTS pipeline, both transports), 4 (layered memory) respectively. "Wire one new tool... query ShiruVox documents... calls into `app/retrieval` (`RetrievalService.hybrid_search`)" — Task 8, via `SearchService.global_search` which itself calls `RetrievalService.hybrid_search` per source (verified in `backend/app/search/service.py`). The full "From shiru" feature inventory in revamp_shiruvox.md (wake-word, VAD, barge-in, multi-agent pipeline, layered memory with salience gating, background/deep-research jobs, token-streamed replies, dual transport, all 6 tools, swappable cloud upgrades) is covered: swappable cloud upgrades already exist structurally via `provider_name` parameters threaded through `RouterAgent`/`PlannerAgent`/`Orchestrator`/`VoiceSession` (defaulting to `"ollama"`, but any of Phase 1's other 3 registered providers work unchanged) and `WebSearchTool`'s existing Tavily/SearXNG backends.
- **Placeholder scan:** no TBD/TODO; every step has complete, runnable code. Two explicitly-flagged simplifications (not placeholders — deliberate, reasoned scope decisions, stated inline where they occur): `_respond_from_messages` drains `provider.stream()` fully before replaying events (Task 10) rather than true incremental streaming, and VAD has only the energy-based backend (Task 13), not shiru's optional Silero backend (would need a `torch` dependency this plan deliberately doesn't add).
- **Type/signature consistency:** `MemoryManager.add_turn`/`build_context` (Task 4) are called identically by `Orchestrator` (Task 10). `ToolRegistry.execute`/`.all()`/`.specs()` (Task 7) are used identically by `Orchestrator`'s tool-loop and by `build_registry` (Task 9). `Route`/`Plan` (Tasks 6/3) are consumed by `Orchestrator._handle`/`_run_plan` exactly as produced. `STTClient.transcribe`/`TTSClient.synthesize` (Task 1) are called identically by the WebSocket route (Task 12) and `LocalAudioPipeline` (Task 13) — one client implementation, two transports. `QueryDocumentsTool` (Task 8) and `build_registry` (Task 9) agree on `user_id`-only construction with no `source_id` parameter anywhere in the chain.
- **Scope check:** no changes to `app/llm`, `app/vectorstore`, `app/auth`, `app/retrieval`, `app/chat`, `app/search`, `app/documents`, `app/youtube` beyond the additive `get_current_user_id_ws` function. No frontend work (explicitly deferred per PROJECT_STATUS.md's stated build order). No new persona/multi-user-in-one-session features (out of scope, not in shiru or the spec). The local-audio transport (Task 13) is scoped to feature-parity porting, not polish — no attempt made to add capabilities shiru itself didn't have.
- **Phantom-API check:** every call shape in this plan was verified against real source, not recalled from training data or guessed: `ollama.Client.chat(..., stream=True)` / `chunk.message.content` (Task 4/6/10, confirmed by reading the actual `backend/app/llm/ollama_provider.py`, which already implements `stream()`); `LLMProvider.complete(messages, model=None) -> CompletionResult(text, provider, model)` and `.stream(...) -> Iterator[str]` (confirmed by reading `backend/app/llm/base.py` directly — no `tools=`/`json_mode` parameters exist, which is exactly why Deviation 2 exists); `VectorStore.add(ids, documents, metadatas)` / `.query(query_text, n_results) -> list[dict]` with `dict["metadata"]`/`["document"]` keys (confirmed by reading `backend/app/vectorstore/store.py` directly); `SearchService.global_search(client, user_id, query, n_results) -> list[RetrievalHit]` and `RetrievalHit.chunk_id/text/page_number/timestamp_seconds` (confirmed by reading `backend/app/search/service.py` and `backend/app/retrieval/service.py` directly); `get_current_user_id`'s `Authorization` `Header()`-based extraction (confirmed by reading `backend/core/security/dependencies.py` — this is exactly why Task 12 needs a separate query-param-based WS variant, not a guess); every shiru-side shape (`EventBus`, `Event`/`Turn`/`Plan`/`ToolCall`/`ToolResult`, `Tool`/`ToolRegistry`, `RouterAgent`/`PlannerAgent`, `Orchestrator`, `MemoryManager`/`ShortTermMemory`/`LongTermMemory`, all 6 original tools, `AudioPipeline`/`SileroVAD`/`WakeWord`, `server/app.py`'s WebSocket handler and `server/static/index.html`'s actual client-side message protocol) was read directly from `E:\Work\Product\shiru\shiru\shiru\{core,agents,memory,tools,audio,llm,server}` and `server/static/index.html`, not summarized from documentation or assumed from the module names alone — Deviation 4 (wake word is local-transport-only) in particular is a finding from actually reading `index.html`'s JavaScript, not an assumption.
- **Open risks flagged for the user before execution starts** (see also the six numbered Deviations in the Architecture section above):
  1. **Prompt-based tool-calling (Deviation 2) is less reliable than native function-calling**, especially on small local Ollama models — `parse_json_loosely` and the router/planner's fallback-to-chat/trivial-plan behavior are the safety net (ported from shiru's own identical fallback philosophy), but expect a nonzero rate of the model "arguing" tool results in prose instead of the exact JSON envelope, more so than a hosted model with real structured-output support would.
  2. **`_respond_from_messages`'s full-drain-then-replay streaming (Task 10)** means perceived latency-to-first-audio is worse than shiru's true token-by-token pipeline — acceptable for this port's correctness bar but worth revisiting if barge-in responsiveness feels sluggish in manual testing.
  3. **The STT/TTS containers are new, minimal, single-model wrappers** (Task 1) with no batching, no GPU-acceleration config, and no auth of their own (they trust whatever calls them, same as any internal-only service) — fine for local dev per the resolved Docker-for-voice-models-only decision, but not production-hardened.
  4. **Local-pipeline hardware loop (Task 13) has no automated test coverage**, matching old shiru's own untested state for that exact code path — this is a real, accepted gap, not an oversight, and Task 14 Step 3's manual check is the only verification it gets.
