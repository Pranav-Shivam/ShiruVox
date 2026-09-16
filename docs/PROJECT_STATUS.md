# ShiruVox — Project Status & Context

Condensed reference for resuming this project cold, with no prior conversation memory.
Last updated: 2026-09-16, during Phase 2b planning.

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
- **Frontend:** React + Vite + Tailwind v4. Still just Phase 0's bare auth-gated shell — **no UI work has happened for any Phase 2 feature yet.**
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
| **Phase 2b** — Conversation & workspace | 📝 **Plan written, not yet executed.** Plan file: `docs/superpowers/plans/2026-09-16-phase2b-conversation-workspace.md` (11 tasks) |
| **Phase 3** — Voice (shiru port) | Not started — next after Phase 2b |
| **Frontend** (Phase 2 + Phase 3 UI, combined) | Not started — deliberately deferred until after Phase 3; Phase 0's bare shell only |
| **Phase 4** — Cutover/archive old repos | Not started |

## What's Actually Built (backend only)

- **Auth:** register/login/JWT, `GET /api/v1/auth/me`.
- **`app/llm`:** 4 providers with `complete()`, hardened error taxonomy (`LLMError`), registry with key guards + instance caching.
- **`app/vectorstore`:** Chroma wrapper (`VectorStore.add/query/delete`), one collection per source.
- **`app/retrieval`:** shared `chunks` table (Postgres `tsvector` + Chroma), hybrid search = HyDE-generated hypothetical answer → vector search + Postgres keyword search → merged via Reciprocal Rank Fusion. Route: `POST /api/v1/retrieval/search`.
- **`app/documents`:** PDF upload (PyMuPDF), page-level chunking (one chunk per non-blank page, `page_number` = real physical page), tags (many-to-many). Routes: upload/list/get/tags.
- **`app/youtube`:** URL → transcript (`youtube-transcript-api`) → ~60s time-window chunks → embed. Routes: submit/list/get.
- **`app/study`:** per-page AI explanation + key terms, cached (`page_summaries` table, keyed `(document_id, page_number)`). Route: get (generates on first request).

All of the above have real Postgres + real Chroma + real Ollama tests, no mocking, and were independently re-verified live (not just unit-tested) during each phase's final review.

## What's Planned But Not Yet Built — Phase 2b (11 tasks, plan already written)

1. Delete dead `app/ingestion` module (decision made: unused, both real ingestion services bypassed it).
2. Add real `stream()` to all 4 LLM providers (verified real streaming APIs via Context7 — see plan for exact call shapes; Phase 1 only ever built non-streaming `complete()`).
3. `conversations`/`messages` tables (one conversation per `(user, source)`, messages have `citations JSONB` + `status` for streaming-failure visibility).
4. `app/chat` storage layer, with this plan's first real pagination pattern (`(items, total)` tuples) — a deliberate, forward-only fix for a gap Phase 2a's review flagged (no pagination anywhere), not retrofitted onto Phase 2a's existing endpoints.
5. `app/chat` service: hardcoded personas (Pranav/expert, Lucas/beginner, Marcus/advanced), single-persona query flow that **always** runs HyDE+context together (no separate classifier — a deliberate simplification decided during Phase 2 brainstorming).
6. Dual-learner mode: two personas take sequential streamed turns sharing context; user can inject a message between turns.
7. `api/v1/chat` routes — SSE streaming (`StreamingResponse`, `text/event-stream`) for both single-persona and dual-learner, conversation list, paginated history.
8. Markdown export (`GET .../export`, raw `text/markdown`, not the JSON envelope).
9. `app/notes` — TipTap workspace persistence, one note per source, autosave endpoint.
10. `app/search` — global cross-document search, reuses `RetrievalService` across all of a user's sources (documented scaling limitation: re-runs HyDE per source rather than sharing one generation — fine for now, would need work at real scale).
11. End-to-end verification.

## Load-Bearing Lessons From Phase 2a (apply these going forward)

1. **IDOR appeared FOUR times in one phase** before it was fully closed. Pattern: any route taking a resource id (`document_id`, `video_row_id`, or — the one that got missed three times before anyone thought to check — a `source_id` inside a request body on a search endpoint) needs an explicit `resource.user_id != user_id → 404` check. Plan 2b's Global Constraints call this out explicitly and every task that adds such a route states the check as a mandatory step, not an afterthought.
2. **Ingestion services must never leave a resource "stuck" in a non-terminal state.** Every ingest path needs two-phase error handling: wrap extraction/fetch AND the chunk-insert+embed phase separately, always end at a terminal `"ready"`/`"failed"` status, clean up orphaned Chroma vectors (not just Postgres rows) on failure.
3. **Zero extracted content is a failure, not a silent success.** A PDF with no text or a video with an empty transcript must mark `"failed"`, not `"ready"` with 0 chunks.
4. **Test isolation must be built proactively for every new table AND for Chroma.** `backend/conftest.py` has a truncate fixture that must be extended for every new table (already extended through Phase 2a's 6 tables); `tests/app/conftest.py` and `tests/api/conftest.py` both need Chroma-isolation fixtures — this was missed for `tests/api/` in Phase 2a and caused a real accumulating leak (189 collections, 59MB) before being fixed.
5. **Ollama's default "thinking" model (`qwen3.5:4b`) intermittently returns an empty completion** under sustained load — this is a genuine, accepted environmental flake (verified via SDK inspection: it correctly reads the `.content` field, not a code bug). When a test fails with `LLMError: LLM provider returned an empty completion.`, retry it in isolation before investigating further — it will very likely pass alone.
6. **Parked technical debt from Phase 2a's final review** (real, documented, not blocking, worth a dedicated cleanup task before or during Phase 3): routes calling repositories directly instead of going through a service layer (this is *why* the IDOR pattern kept recurring — the check lives in route bodies instead of being structurally unforgettable inside service methods); 3 places do raw SQL against `public.chunks` instead of going through `ChunkRepository` (2 of them hard-deletes on a soft-deletable table); no pagination on Phase 2a's existing list endpoints (`GET /documents`, `GET /youtube`); a hardcoded prompt-parsing edge case in `app/study` (splits on the *first* regex match, so an explanation containing a `key_terms:`-like substring before the real marker would still misparse — low risk, not fixed).

## Immediate Next Step

Execute Plan 2b via subagent-driven-development, exactly like Phase 2a: `sdd-workspace` → preflight conflict scan → Task 1 dispatch → per-task review/fix loop → final whole-branch review → one fix wave → one re-review → finish the branch.

After Phase 2b: the backend for all of Phase 2's originally-scoped features is done. Per explicit user decision (2026-09-16), frontend work is deliberately deferred — do NOT start frontend next. Build order is: Phase 2b backend (in progress) → **Phase 3 (shiru voice port, backend)** → **Frontend** (one combined pass covering both Phase 2's doc/chat UI and Phase 3's voice UI, rather than building Phase 2 UI twice) → Phase 4 (cutover/archive old repos). Reasoning: avoids building/discarding an interim Phase-2-only UI before voice's requirements are known.
