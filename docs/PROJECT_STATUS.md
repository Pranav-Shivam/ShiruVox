# ShiruVox — Project Status & Context

Condensed reference for resuming this project cold, with no prior conversation memory.
Last updated: 2026-09-17, Phase 2b done, Phase 3 plan written and execution underway, frontend first pass done and verified.

## What This Project Is

Consolidating 5 scattered personal projects into one product, **ShiruVox**, with zero feature loss:
AudibleMind, chat_with_youtube, MindMap, AI-Notes (document/AI apps), and shiru (voice assistant, ported whole in Phase 3).
Fresh rewrite, new repo at `E:\Work\Product\ShiruVox`. Old repos get archived once parity is verified (Phase 4).

Full feature inventory and phase breakdown: `revamp_shiruvox.md` (repo root).

## Architecture (decided, stable)

- **Backend:** FastAPI, Python 3.11, layered `app/{module}` + `api/v1/{module}` per `module-architecture.md`'s rules (constant/enum/schema/repository/service + request/response/routes).
- **DB:** Postgres 18, local. SQL-file migrations (no Alembic) in `backend/migrations/`, applied via `python -m migrations.apply`, tracked in `public._migrations`.
- **Vector store:** ChromaDB, embedded, one collection per `(source_type, source_id)`, e.g. `document_<id>` / `video_<id>`. Fixed embedding model always: `nomic-embed-text` via Ollama (never varies per source).
- **LLM:** 4 providers (OpenAI/Anthropic/Gemini/Ollama), runtime-switchable, abstracted behind `app/llm/base.py`'s `LLMProvider` ABC (`complete()` and, as of Phase 2b, `stream()`). Ollama is local-first and always the one guaranteed-available provider for tests/dev.
- **Auth:** JWT, `core.security.get_current_user_id` FastAPI dependency used everywhere.
- **DBClient contract** (frozen since Phase 0): `fetch(sql, params) -> (cols, rows)`, `execute(sql, params) -> int` (rowcount, has its own try/except/rollback). Repository writes always use `execute()` then a follow-up read — never `fetch()+RETURNING`.
- **Frontend:** React 19 + Vite + Tailwind v4 + react-router-dom v7. Phase 0's auth shell plus a first-pass Phase 2 UI (started 2026-09-17, commit `034ecfe`) — real login/register form, `Layout` sidebar nav, `Sources` (document/video list + PDF upload + YouTube submit), `Workspace` (per-source Chat/Notes tabs), `ChatPanel` (SSE-streamed replies via `fetch`+`ReadableStream`, dual-learner toggle with per-persona colored bubbles, citation chips, Markdown export download), `NotesPanel` (debounced-autosave textarea, TipTap deferred), `Search` (global search results). `lib/api.ts` is now a full typed client for all Phase 2 endpoints. Verified 2026-09-17: `npm run build` clean, `npm run test` 3/3 passing. Known gap: `GlobalSearchHitResponse` (backend) has no `source_id`/title, so search results can't show which document/video a hit came from — backend fix needed, not frontend's to solve. Functional-over-polished by design, to be fine-tuned later.
- **Python interpreter for all commands:** `C:\Users\prana\AppData\Local\Programs\Python\Python311\python.exe` (plain `python`/`pytest` sometimes resolves to an unrelated venv on this machine).

## How This Project Gets Built (process, matters for resuming)

- Every phase: brainstorm (if architecturally new) → write a detailed implementation plan (`docs/superpowers/plans/YYYY-MM-DD-<name>.md`) → execute via **subagent-driven development**: a fresh subagent implements each task via strict TDD, a fresh subagent reviews it, findings get fixed in a bounded loop, then a final whole-branch review (opus) with exactly ONE fix wave + ONE re-review.
- Ledger for the currently-executing plan lives at `.superpowers/sdd/<plan-basename>/progress.md` (git-ignored scratch — safe to delete once a phase's final review is clean, though the delete is usually blocked by a safety hook and left in place harmlessly).
- **Standing user instruction:** "always fan out agents to do the tasks" — never implement inline, always dispatch. Also: "build without asking, use recommended defaults, keep going through remaining tasks" — the controller has been operating with full autonomy since that instruction, using its own judgment on design choices and triaging review findings without stopping to check in.
- No separate git branches or worktrees used — everything lands directly on `master`. No remote configured yet (deliberate, revisit later).

## Phase Status

| Phase | Status |
|---|---|
| **Phase 0** — Repo & skeleton | ✅ Done, merged |
| **Phase 1** — Platform foundation (auth, LLM abstraction, vectorstore) | ✅ Done, merged |
| **Phase 2a** — Ingestion & retrieval | ✅ Done, merged (13 tasks + final review + 1 fix wave + 1 re-review, all clean) |
| **Phase 2b** — Conversation & workspace | ✅ Done, merged (11 tasks + Task 11 e2e verification passed live: chat SSE, history, export, notes, dual-learner, global search) |
| **Phase 3** — Voice (shiru port) | 🚧 **Executing.** Plan file: `docs/superpowers/plans/2026-09-17-phase3-voice-subsystem.md` (14 tasks) — Tasks 1-9 done, Tasks 10-14 remaining |
| **Frontend** | ✅ First pass done 2026-09-17 (`034ecfe`), build+tests verified — see below |
| **Phase 4** — Cutover/archive old repos | Not started |

## What's Actually Built (backend only)

- **Auth:** register/login/JWT, `GET /api/v1/auth/me`.
- **`app/llm`:** 4 providers with `complete()`, hardened error taxonomy (`LLMError`), registry with key guards + instance caching.
- **`app/vectorstore`:** Chroma wrapper (`VectorStore.add/query/delete`), one collection per source.
- **`app/retrieval`:** shared `chunks` table (Postgres `tsvector` + Chroma), hybrid search = HyDE-generated hypothetical answer → vector search + Postgres keyword search → merged via Reciprocal Rank Fusion. Route: `POST /api/v1/retrieval/search`.
- **`app/documents`:** PDF upload (PyMuPDF), page-level chunking (one chunk per non-blank page, `page_number` = real physical page), tags (many-to-many). Routes: upload/list/get/tags.
- **`app/youtube`:** URL → transcript (`youtube-transcript-api`) → ~60s time-window chunks → embed. Routes: submit/list/get.
- **`app/study`:** per-page AI explanation + key terms, cached (`page_summaries` table, keyed `(document_id, page_number)`). Route: get (generates on first request).
- **`app/chat`:** conversations/messages (one conversation per `(user, source)`), hardcoded personas (Pranav/expert, Lucas/beginner, Marcus/advanced), single-persona query flow (always HyDE+context, no classifier), dual-learner mode (two personas take sequential streamed turns sharing context). Routes: SSE send-message, SSE dual-learner, conversation list, paginated history, Markdown export.
- **`app/notes`:** one note per source, get-or-create + update (TipTap-ready, autosave endpoint; frontend still plain-textarea first pass).
- **`app/search`:** global cross-document search, reuses `RetrievalService` across all of a user's sources (documented scaling limitation: re-runs HyDE per source rather than sharing one generation — fine for now, would need work at real scale). Route: `POST /api/v1/search`.

All of the above have real Postgres + real Chroma + real Ollama tests, no mocking, and were independently re-verified live via Task 11's e2e curl walkthrough (register → login → upload → chat SSE → history → export → notes → dual-learner → search, all confirmed working against a live server 2026-09-17).

## Load-Bearing Lessons From Phase 2a (apply these going forward)

1. **IDOR appeared FOUR times in one phase** before it was fully closed. Pattern: any route taking a resource id (`document_id`, `video_row_id`, or — the one that got missed three times before anyone thought to check — a `source_id` inside a request body on a search endpoint) needs an explicit `resource.user_id != user_id → 404` check. Plan 2b's Global Constraints call this out explicitly and every task that adds such a route states the check as a mandatory step, not an afterthought.
2. **Ingestion services must never leave a resource "stuck" in a non-terminal state.** Every ingest path needs two-phase error handling: wrap extraction/fetch AND the chunk-insert+embed phase separately, always end at a terminal `"ready"`/`"failed"` status, clean up orphaned Chroma vectors (not just Postgres rows) on failure.
3. **Zero extracted content is a failure, not a silent success.** A PDF with no text or a video with an empty transcript must mark `"failed"`, not `"ready"` with 0 chunks.
4. **Test isolation must be built proactively for every new table AND for Chroma.** `backend/conftest.py` has a truncate fixture that must be extended for every new table (already extended through Phase 2a's 6 tables); `tests/app/conftest.py` and `tests/api/conftest.py` both need Chroma-isolation fixtures — this was missed for `tests/api/` in Phase 2a and caused a real accumulating leak (189 collections, 59MB) before being fixed.
5. **Ollama's default "thinking" model (`qwen3.5:4b`) intermittently returns an empty completion** under sustained load — this is a genuine, accepted environmental flake (verified via SDK inspection: it correctly reads the `.content` field, not a code bug). When a test fails with `LLMError: LLM provider returned an empty completion.`, retry it in isolation before investigating further — it will very likely pass alone.
6. **Parked technical debt from Phase 2a's final review** (real, documented, not blocking, worth a dedicated cleanup task before or during Phase 3): routes calling repositories directly instead of going through a service layer (this is *why* the IDOR pattern kept recurring — the check lives in route bodies instead of being structurally unforgettable inside service methods); 3 places do raw SQL against `public.chunks` instead of going through `ChunkRepository` (2 of them hard-deletes on a soft-deletable table); no pagination on Phase 2a's existing list endpoints (`GET /documents`, `GET /youtube`); a hardcoded prompt-parsing edge case in `app/study` (splits on the *first* regex match, so an explanation containing a `key_terms:`-like substring before the real marker would still misparse — low risk, not fixed).

## What's Planned But Not Yet Built — Phase 3 (14 tasks, plan already written)

Plan file: `docs/superpowers/plans/2026-09-17-phase3-voice-subsystem.md`. Ports old shiru (`E:\Work\Product\shiru\shiru`) whole into `app/voice/` + a WebSocket route, reusing `app/llm/`, `app/vectorstore/`, `app/auth/`, and wiring one genuinely new tool (`query_documents`) into shiru's tool-loop via Phase 2b's `SearchService.global_search`.

Six documented architecture deviations from old shiru (each justified against its real source, not guessed): STT/TTS become separate HTTP microservices (faster-whisper/Kokoro) instead of in-process libraries — **originally Docker-only, reversed 2026-09-17**: on this dev machine (RTX 4060) the primary/recommended way to run them is as two local GPU-accelerated Python processes (`python backend/scripts/start_voice_services.py`, `STT_DEVICE=cuda`/`STT_COMPUTE_TYPE=float16`), since Docker adds real overhead for no benefit when the GPU is already local (Windows GPU passthrough needs WSL2 + NVIDIA Container Toolkit) and the old CPU-only Docker default left the GPU idle; `docker-compose.voice.yml` and the two `Dockerfile`s are kept as the documented alternative (container isolation, or deploying to a machine without a preinstalled Python env), not deleted. See `backend/services/stt/requirements.txt`/`backend/services/tts/requirements.txt` for GPU install commands. **Known live blocker on this machine:** Windows Smart App Control (Enforced) blocks loading unsigned native DLLs from `ctranslate2`, `av` (faster-whisper's deps), and `torch` (Kokoro's dep) — `WinError 4551 "An Application Control policy has blocked this file"` — independent of CPU vs GPU. Verified 2026-09-17: `pip install faster-whisper nvidia-cublas-cu12 nvidia-cudnn-cu12` succeeds cleanly, but `import faster_whisper` / `import torch` both fail with this error until Smart App Control is turned off (Settings > Windows Security > App & browser control). This blocks the local-process path entirely on this machine until resolved — Docker (a Linux container) is unaffected by this Windows-host policy, so it remains a real fallback if SAC can't be disabled; tool-calling is prompt-engineered JSON instead of native function-calling (`app/llm.LLMProvider.complete()` has no `tools=`/`json_mode` param, and that interface isn't being changed); episodic memory moves from per-process SQLite to Postgres (`voice_turns`/`voice_facts`, user-scoped) with a per-user Chroma memory collection; wake-word/VAD only apply to a new local-CLI transport, not the WebSocket route (old shiru's actual browser client is click-to-talk, no wake-word/VAD code — confirmed by reading its real `server/static/index.html`); the vision tool bypasses `app/llm` via raw HTTP to Ollama (image content blocks don't fit `ChatMessage`'s text-only shape, matching what shiru's own vision tool already does); `query_documents` is IDOR-safe by construction (`user_id` bound at `ToolRegistry` build time, never a tool-call argument).

Open risks flagged in the plan's Self-Review Notes: prompt-based tool-calling is less reliable than native function-calling on small local models (mitigated by the same graceful-fallback pattern shiru's own router/planner already use); the orchestrator's streamed reply fully drains `LLMProvider.stream()` off-thread before replaying it as events (correctness-preserving, not true low-latency incremental streaming — `app/llm`'s interface isn't being changed for this); new STT/TTS containers are minimal/unauthenticated (fine for local dev, not production-hardened); the local hardware audio loop has zero automated test coverage (matches old shiru's own untested state there — Task 14 covers it as manual-only verification).

## Immediate Next Step

Phase 2b backend is done. Frontend first pass is done and verified (reversing the earlier defer-until-after-Phase-3 decision — user explicitly chose to accept the rework risk that deferring was meant to avoid). Phase 3 (voice) execution is underway: Tasks 1-9 done and committed (STT/TTS Docker clients, `voice_turns`/`voice_facts` tables, core types + EventBus, layered memory, JSON tool-call parsing, router/planner agents, tool framework + web_search/execute_code, `query_documents`, remaining tools + registry). Remaining: Task 10 (orchestrator), Task 11 (`VoiceSession` composition root), Task 12 (WebSocket route), Task 13 (local audio transport), Task 14 (e2e verification).
