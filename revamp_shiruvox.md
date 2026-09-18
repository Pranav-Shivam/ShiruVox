# ShiruVox — Revamp Plan

Consolidate 5 scattered personal projects (AudibleMind, chat_with_youtube, MindMap, AI-Notes, shiru)
into one product, **ShiruVox**, with zero feature loss. Fresh rewrite, new repo. Old 4 repos
(shiru excluded from that list — it's ported whole in Phase 3) get archived once parity is verified.

This doc is the thing to review. Nothing gets built until you approve it.

---

## Source Locations

| Project | Path |
|---|---|
| AudibleMind | `E:\Work\Product\AudibleMind` |
| chat_with_youtube | `E:\Work\Product\chat_with_youtube` |
| MindMap | `E:\Work\Product\MindMap` |
| AI-Notes | `E:\Work\AI-Notes` |
| AI-Notes (stale dup) | `E:\Work\Learning\AI-notes` — confirmed stale, deleted in Phase 4 |
| shiru | `E:\Work\Product\shiru\shiru` |
| ShiruVox (new) | `E:\Work\Product\ShiruVox` |

---

## 0. Open Questions

1. ~~Primary relational/metadata DB~~ — **Resolved: Postgres, local.** Considered CouchDB (used by
   3 of the old apps) but rejected: local latency is the same for both (loopback, not network), and
   Postgres fits `module-architecture.md`'s `repository.py` pattern (`client.fetch(sql, params)`,
   sort-column whitelist, `DB_NAME.SCHEMA_NAME.TABLE` naming) with zero edits to the rules doc.
   CouchDB would have forced rewriting that pattern for a document-store shape (view-based fetch,
   no SQL sort/injection concerns) for no query-capability gain — the app needs ad-hoc sort/filter/
   pagination (global search, threaded conversations) that SQL indexes handle natively and CouchDB
   views don't. `get_db_client` returns a Postgres connection/cursor wrapper implementing this same
   `fetch(sql, params) -> (cols, rows)` contract — no existing internal package to reuse, built fresh
   in Phase 1.
2. ~~Wake word~~ — **Resolved: keep "Hey Shiru".**
3. ~~Docker for Phase 3~~ — **Resolved: Docker for voice models only** (STT/TTS containers), rest of
   the stack (backend, frontend, Postgres, Chroma) stays plain local dev as decided for the foundation.

---

## 1. Stack (decided)

| Concern | Choice | Source |
|---|---|---|
| Backend | FastAPI, Python | all 4 doc apps used FastAPI already |
| Backend module structure | layered `app/{module}` + `api/v1/{module}` per `module-architecture.md` | your rules doc |
| Relational/metadata DB | Postgres, local | resolved — see open question #1 |
| Frontend | React + Vite + Tailwind | MindMap/AudibleMind |
| Vector store | ChromaDB, embedded | MindMap; also what shiru already uses for its memory — one less moving part when Phase 3 lands |
| LLM providers | OpenAI, Anthropic, Gemini, Ollama — runtime-switchable | MindMap's abstraction, generalized |
| Auth | JWT, multi-user | MindMap |
| Deployment | plain local dev (uvicorn + vite dev, Postgres+Chroma local); Phase 3's STT/TTS models run in Docker | your call |
| Repo | new repo at `E:\Work\Product\ShiruVox` | your call |

---

## 2. Feature Inventory — nothing here gets dropped

### From AudibleMind
- PDF upload → click a chunk → opens an AI tutoring conversation scoped to that chunk
- Named personas with distinct voice/level: **Pranav** (expert), **Lucas** (beginner), **Marcus** (advanced)
- Three chat modes: direct Q&A, single-learner, dual-learner (two personas discuss, user watches/joins)
- Query classifier: routes new-topic questions through HyDE retrieval, routes follow-ups through direct
  conversation context — prevents conversation memory from polluting fresh-topic retrieval
- Export any conversation as Markdown

### From chat_with_youtube
- Paste a YouTube URL → auto transcript fetch → chunk → embed → index
- Multi-turn conversational chat over that video's transcript, with citations/retrieved-context shown
- Fixed embedding model policy (don't let embedding model vary per-video — breaks index comparability)
- Health/status indicator for embedding provider and chat provider reachability
- Per-source vector cache (was FAISS per video; becomes a Chroma collection per source)

### From MindMap (PDF Study App)
- Per-page PDF ingestion (extract + chunk + embed at page granularity, not whole-doc)
- AI-generated explanation + key-terms summary per page
- Streaming (SSE) Q&A answers with inline citations
- Retrieval scope control per question: this page only / ±2 pages / entire document
- Hybrid retrieval: vector search + keyword/text search combined
- Persistent Q&A history per document
- Global search across all documents
- Resizable split-pane UI (document viewer + chat side by side)
- Runtime-switchable LLM provider (OpenAI/Claude/Gemini/Ollama)
- JWT auth

### From AI-Notes
- PDF upload, text extraction + chunking
- Semantic search across documents
- AI Q&A scoped to one document or across all documents
- Threaded conversations with context-aware follow-up handling
- HyDE retrieval: generate a hypothetical answer first, embed *that* to search — improves recall on
  vague/underspecified questions
- Rich-text workspace editor (TipTap) alongside the PDF viewer, for taking your own notes next to the AI chat
- Tag management for organizing documents

### From shiru (Phase 3 — ported whole, not feature-picked)
- Wake-word activation, VAD turn detection, local STT (faster-whisper), local TTS (Kokoro-82M)
- Mid-sentence barge-in / interrupt handling
- Multi-agent pipeline: router → planner → tool-loop
- Layered memory: short-term conversation window + long-term vector memory + episodic SQLite log with
  salience gating (not everything gets remembered equally)
- Background/deep-research jobs that inject results asynchronously mid-conversation
- Token-streamed LLM replies chunked to speech output as they arrive (not wait-for-full-response)
- Dual transport: local mic/speaker device *or* browser WebSocket client, both driven by one shared
  orchestrator — lets ShiruVox be talked to locally or from a browser tab
- Tools: web search, file/document search, code execution, browser automation, image/vision understanding
- Swappable cloud upgrades: Anthropic/OpenAI (LLM), Deepgram/ElevenLabs (STT/TTS), Tavily (search) —
  all optional, local-first by default

### Explicitly out of scope (superseded 2026-09-17, see Phase 5)
~~CodeReviewer, MD2PDF, string-diff-tool, TODO app, VideoCall-WebRTC — unrelated utility tools, left
untouched in `Product/`.~~ User overrode this 2026-09-17: MD2PDF, VideoCall-WebRTC, and
CodeReviewer (as PR_Review_Agent) are now in scope — see Phase 5. `string-diff-tool` and `TODO app`
remain out of scope (not requested).

---

## 3. Phases

### Phase 0 — Repo & skeleton
- Init new git repo at `E:\Work\Product\ShiruVox`
- Backend skeleton: `backend/core/` (settings, DB session per open question #1, JWT security) — path
  corrected 2026-09-16 to match `backend_structure.txt`'s naming/layout convention adopted mid-Phase-0
  (see `docs/superpowers/plans/2026-09-16-phase0-shiruvox-skeleton.md`'s header ruling; originally
  written as `backend/app/core/` before that convention existed), `backend/api/v1/` router mount
  point, `main.py`
- Frontend skeleton: React + Vite + Tailwind, empty auth-gated shell
- **Verify:** backend boots (`uvicorn main:app`), frontend dev server boots, a health-check route
  returns 200 through both.

### Phase 1 — Platform foundation
- `app/llm/` — provider abstraction (`base.py` + one adapter per provider: openai/anthropic/gemini/ollama),
  runtime-switchable per request or per user setting
- `app/vectorstore/` — Chroma wrapper: add/query/delete, one collection per document/video source
- `app/ingestion/` — pluggable source contract (`base.py` defines the interface Phase 2's `pdf.py` and
  `youtube.py` implement)
- `app/auth/` — JWT register/login/session, following `module-architecture.md` layer rules
  (repository/service/api split, soft-delete, `ApiResponse[T]` envelope)
- **Verify:** can register a user, log in, get a JWT; can swap LLM provider via config and get a
  successful completion from at least 2 providers; can add + query a test doc's chunks in Chroma.

### Phase 2 — Document/YouTube RAG subsystem (the big one — merges all 4 doc apps)
Each becomes its own module under `app/{module}` + `api/v1/{module}`, per the architecture rules:

- `app/documents/` — PDF upload, page-level extraction/chunking (from MindMap), tag management (from AI-Notes)
- `app/youtube/` — URL → transcript → chunk → embed (from chat_with_youtube), fixed-embedding-model policy
- `app/retrieval/` — hybrid vector+text search (MindMap), HyDE query path (AI-Notes/AudibleMind), scope
  control (this page / ±2 / whole doc / whole video)
- `app/chat/` — conversation threads (AI-Notes), personas + dual-learner mode (AudibleMind), query
  classifier for new-topic-vs-followup routing (AudibleMind), streaming SSE answers with citations (MindMap),
  Markdown export (AudibleMind)
- `app/study/` — per-page AI explanation + key terms (MindMap)
- `app/search/` — global cross-document search (MindMap)
- Frontend: split-pane doc/video viewer + chat (MindMap layout), TipTap workspace editor ported into
  React+Vite (from AI-Notes' Next.js version), persona picker UI (AudibleMind)
- **Verify:** for each of the 4 old apps, walk its main user flow end-to-end in ShiruVox and confirm
  same-or-better output. This is the actual feature-parity gate before archiving old repos.

### Phase 3 — Voice subsystem (shiru port)
- New `app/voice/` + WebSocket route, reusing `app/llm/`, `app/vectorstore/`, `app/auth/` from Phase 1 —
  no changes to those modules' public interface, per the "isolation" goal from the original design
- Port shiru's event-bus, agent router/planner/tool-loop, STT/TTS pipeline, layered memory
- Wire one new tool into shiru's tool-loop: "query ShiruVox documents" → calls into Phase 2's
  `app/retrieval/` — this is what makes voice able to answer from your PDFs/videos, not just chat
- **Verify:** wake word triggers, a spoken question gets a spoken answer, barge-in interrupt works,
  and asking about a previously-uploaded PDF's content by voice returns the right retrieved answer.

### Phase 4 — Cutover
- Confirm Phase 2 + Phase 3 verification gates both passed
- Archive `Product/AudibleMind`, `Product/chat_with_youtube`, `Product/MindMap`, `Product/AI-Notes`,
  and `Product/shiru` (git tag or move to an `_archive/` folder — your call at the time)
- Delete `E:\Work\Learning\AI-notes` (confirmed stale duplicate, superseded by `AI-Notes`, safe once
  `AI-Notes` itself is archived under ShiruVox)

---

### Phase 5 — 5 standalone utility features (added 2026-09-17, from `new_feature.txt`)
Not from the original 5-app consolidation — 5 separate personal-project repos, user asked to fold
them into ShiruVox as new features, overriding the earlier out-of-scope call above.

- `Product/AudioPlayer` (React, dark UI, drag-drop upload, 0.5x-2x speed) → new `app/audio` +
  `api/v1/audio` source-type module (upload/list/get/stream), ported player UI as a new Sources
  tab + standalone page. No transcription/RAG — playback only, matches source repo's scope.
- `Product/speech-to-text` (misnomer — it's browser Web Speech API dictation + Ollama grammar
  cleanup via `POST /clean-text`) → dictation mic button added to `NotesPanel`, browser does STT
  (Web Speech API, client-side, no audio leaves the browser), backend cleanup goes through
  `app/llm`'s provider abstraction (not hardcoded Ollama/phi3) so any configured provider works.
  Stateless, no DB persistence, no new table.
- `Product/VideoCall-WebRTC` (P2P, PeerJS room mode + manual SDP fallback, no signaling server) →
  frontend-only `/videocall` page, ported as-is. No backend module — matches source repo's
  zero-server design, nothing to persist.
- `Product/MD2PDF` (vanilla JS, marked+DOMPurify+Mermaid, CSS Paged Media PDF export) → adds an
  "Export as PDF" option alongside the existing Markdown export in `ChatPanel`/`NotesPanel`.
  Frontend-only (`frontend/src/lib/exportPdf.ts`), no new backend module — reuses content already
  in the DOM/API responses.
- `Product/PR_Review_Agent` (single-file, Azure DevOps + hardcoded Anthropic key client-side) →
  new `app/pr_review` + `api/v1/pr_review` module. Azure DevOps PAT/org stay session-only in the
  browser (never persisted server-side — matches source repo's privacy model and avoids a
  credential-storage security review); backend is a stateless proxy that takes a diff/PR context
  and returns a structured review via `app/llm` (multi-provider, replaces the hardcoded Anthropic
  key so the API key is never exposed client-side). No DB table, no repository layer — service
  only, since there's nothing to persist in this scope.

**Verify:** each of the 5 is reachable from a sidebar nav link, does its one job against a live
backend where it has one, and `npm run build` / `pytest` stay green.

---

## 4. Execution rules for whoever builds this (from your `module-architecture.md`)

- Every backend feature module = 4-layer structure: `constant/enum/schema/mapping/helper/repository/service`
  in `app/{module}`, `request/response/route` in `api/v1/{module}`. No exceptions, no shortcuts.
- Repository layer: no business logic, returns typed dataclasses, soft-delete only, try/except+rollback
  on every write, sort-column whitelist enforced.
- Service layer: never touches DB client directly, always via `self._repo`.
- Every route: `ApiResponse[T]` envelope, `summary=`/`description=` on every decorator.
- No raw dicts crossing layer boundaries.
- Clarify-before-build: any ambiguity hit mid-phase gets surfaced as a question, not silently resolved.
- Every phase ends with a stated, run verification step (see "Verify:" lines above) — no phase is
  marked done without it actually being run.
- Bounded edits only — Phase N's implementation doesn't drift into refactoring Phase N-1's modules
  unless a verification failure requires it.

---

## 5. What happens after you review this

Once you're happy with phases/features/open-questions above, Phase 0 gets its own detailed
implementation plan (via the writing-plans flow) before any code is written — this doc is the
map, not the turn-by-turn instructions.
