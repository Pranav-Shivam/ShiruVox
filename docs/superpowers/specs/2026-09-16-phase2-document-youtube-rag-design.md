# Phase 2 — Document/YouTube RAG Subsystem: Design

Merges all 4 old document apps (AudibleMind, chat_with_youtube, MindMap, AI-Notes) into
ShiruVox, per `revamp_shiruvox.md`'s Phase 2 section. This is the biggest phase — 7 new
backend modules, each following `module-architecture.md`'s 4-layer pattern, built on
Phase 1's `app/llm`, `app/vectorstore`, `app/ingestion`, `app/auth`.

## Modules

| Module | Owns | Source feature(s) |
|---|---|---|
| `app/documents` | `documents`, `tags`, `document_tags` tables | PDF upload, page-level extraction/chunking (MindMap), tag management (AI-Notes) |
| `app/youtube` | `videos` table | URL → transcript → chunk → embed (chat_with_youtube), fixed-embedding-model policy |
| `app/retrieval` | `chunks` table (Postgres, `tsvector` col) + Chroma collections | hybrid vector+text search (MindMap), HyDE (AI-Notes/AudibleMind), scope control |
| `app/chat` | `conversations`, `messages` tables | threaded conversations (AI-Notes), personas + dual-learner (AudibleMind), streaming SSE + citations (MindMap), Markdown export (AudibleMind) |
| `app/study` | `page_summaries` table (cache) | per-page AI explanation + key terms (MindMap) |
| `app/notes` | `notes` table | TipTap workspace content (AI-Notes) |
| `app/search` | none (reuses `app/retrieval`) | global cross-document search (MindMap) |

`app/retrieval` is the single owner of chunk storage/search regardless of source type —
`app/documents` and `app/youtube` do source-specific extraction/chunking but call into
`app/retrieval`'s repository to persist chunks. This keeps the search layer single-owner
instead of duplicating a near-identical chunks table per source type.

## Data model

All tables: 2-part Postgres naming (`public.<table>`), soft-delete (`deleted_at`), audit
columns (`created_by`/`updated_by`/`created_at`/`updated_at`), per module-architecture.md
invariants.

- `documents(id, user_id, title, filename, page_count, status, ...)`
- `tags(id, user_id, name)`, `document_tags(document_id, tag_id)` — many-to-many
- `videos(id, user_id, url, title, transcript_fetched_at, status, ...)`
- `chunks(id, source_type, source_id, page_or_timestamp, position, text, tsvector_col, chroma_id, ...)`
  — `source_type` (`'document'` | `'video'`) discriminates so retrieval treats both uniformly
- `conversations(id, user_id, source_type, source_id, created_at, ...)` — one thread per
  (user, source), matching AI-Notes' per-document Q&A history model
- `messages(id, conversation_id, role, persona_id, content, citations jsonb, status, created_at)`
  — `status` (`'ok'` | `'failed'`) so a streaming failure still persists the partial output
- `notes(id, user_id, source_type, source_id, content, updated_at)` — one note per source
- `page_summaries(id, document_id, page_number, explanation, key_terms, generated_at)` — cache,
  regenerated on demand if missing

Chroma: one collection per `(source_type, source_id)`; each chunk's embedding metadata links
back to `chunks.id`.

`status` fields (`documents.status`, `videos.status`, `messages.status`) follow a
`pending → ready | failed` lifecycle — ingestion/generation failures are visible states, not
silent drops.

## Chat query flow

1. User sends a message in a conversation scoped to a source, with a retrieval-scope
   selection (this page / ±2 pages / whole doc / whole video; n/a for `app/search`).
2. `app/chat` calls `app/retrieval`: generates a HyDE hypothetical answer via the configured
   LLM provider, embeds it, runs vector search (Chroma) + keyword search (Postgres
   `ts_rank` on `chunks.tsvector_col`), both scoped by the page/position filter, merges via
   **Reciprocal Rank Fusion** (rank-based, no cross-scale score normalization needed).
3. `app/chat` builds the prompt: system prompt (persona or default), retrieved chunks as
   context, recent conversation history (last N messages) — both retrieval and conversation
   context are always included on every turn; no separate new-topic-vs-follow-up classifier
   call. The main LLM call is trusted to reconcile relevance itself.
4. LLM streams the completion via SSE; `app/chat` persists the assistant message with
   citations (chunk ids → page/timestamp) once streaming completes, or with `status='failed'`
   and whatever partial content streamed if it errors mid-stream.
5. **Dual-learner mode**: steps 2-3 build the shared retrieval/history context once, then two
   sequential LLM calls (one per persona's system prompt) are orchestrated turn-by-turn, each
   streamed as it completes. The user can inject a message between any two turns; that
   message becomes part of both personas' context for the next turn.

## Personas

Hardcoded in `app/chat/constant.py` — name, system-prompt fragment, level (Pranav/expert,
Lucas/beginner, Marcus/advanced) — not a DB table, not user-editable. No admin/config UI
exists for this yet and nothing has asked for user-defined personas; adding a CRUD module
now would be scope creep against Phase 2's actual deliverable.

## Error handling

- **Streaming failures**: SSE emits an error event; the partial assistant message (if any)
  persists with `status='failed'` rather than being silently dropped.
- **Ingestion failures** (bad PDF, video with no transcript available): the source row
  persists with `status='failed'` and a clear user-facing error; no chunks/embeddings are
  created for a failed ingestion.
- **Phase 1 LLM subsystem debt becomes load-bearing here.** Phase 1's final review parked
  I6 (no `LLMError` taxonomy), I7 (registry's missing-key failure modes collide across
  providers), I8 (no None-guard on completion text), I9 (per-call client construction, no
  caching) because nothing consumed `app/llm` yet. Phase 2's chat/study modules are the
  first real consumers, so Phase 2's implementation plan opens with a task that closes
  these four before building chat on top of them — not deferred further.

## Explicitly out of scope for Phase 2

Multi-user sharing of a single document, real-time collaborative editing of notes, persona
customization UI, conversation branching/forking. None of the 4 source apps had these;
adding them now would be scope creep beyond feature-parity.

## Testing approach

Matches Phase 0/1's established pattern: real Postgres + real Chroma + real local Ollama,
no mocking. Cloud LLM provider paths stay `skipif`-gated on `get_settings()` (per Phase 1's
I21 fix), so chat/dual-learner tests default to Ollama locally and cloud paths light up
automatically once a key is added. SSE streaming is tested via FastAPI `TestClient`'s stream
support, asserting on the accumulated event sequence rather than a single final blob.
`app/retrieval`'s RRF merge logic gets dedicated unit tests against deterministic input rank
lists, independent of a live search call. Each of the 7 modules gets its own
repository/service test file, following Phase 1's per-layer test structure.

## Self-review notes

- **Placeholder scan**: no TBD/TODO; every module's ownership and every table's shape is
  concrete.
- **Internal consistency**: `chunks`' `source_type` discriminator is used consistently by
  `app/retrieval`, `app/documents`, `app/youtube`, and citation storage in `messages`; no
  module reintroduces a per-source chunks table.
- **Scope check**: appropriately sized for one implementation plan — 7 modules is large but
  they share one data-flow story (ingest → chunk → embed → retrieve → chat), unlike Phase 1's
  4 unrelated subsystems (llm/vectorstore/ingestion/auth) which genuinely didn't interact.
  If the implementation plan itself grows unwieldy once written, it can still be split into
  two dispatch groups (ingestion-side: documents/youtube/retrieval/study; conversation-side:
  chat/notes/search) without changing this design.
- **Ambiguity check**: the "always do both" retrieval+context decision (no classifier)
  resolves the one place AudibleMind's original design and this plan diverge — noted
  explicitly above rather than left implicit.
