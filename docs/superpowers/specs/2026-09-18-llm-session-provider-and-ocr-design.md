# Session-Scoped LLM Provider (BYOK) + Vision-Based OCR — Design

## Goal

Two related features, one spec (share the same provider-resolution plumbing):

1. Let a user pick which LLM provider (OpenAI / Anthropic / Gemini / Ollama)
   powers their session, optionally with their own API key, at login or any
   time after — no storage, expires on logout. Falls back to the server's
   `.env` key when the user supplies none.
2. Fix image-only PDFs (scanned pages, no text layer) currently failing
   ingestion by transcribing them with a vision-capable LLM instead of
   traditional OCR (Tesseract benchmarks near-zero on math/diagrams; vision
   LLMs 77-83% per olmOCR-Bench — see prior research in this thread).

Embeddings are excluded from provider choice in both features — confirmed
`app/vectorstore/embedding.py` has no dependency on `app/llm`'s registry, so
this requires no special-casing, only leaving it alone.

## Non-goals

- No server-side session store, no DB table, no JWT claim for the key.
- No auto-pulling Ollama models — recommendation is informational only.
- No OCR fallback for born-digital PDFs (unaffected, unchanged).
- No retry/queue system for OCR — synchronous, same as today's ingestion.

## Architecture: session provider + BYOK

**Transport:** two optional request headers, sent by the frontend on every
API call: `X-LLM-Provider` and `X-LLM-Api-Key`. Never a JWT claim (JWTs are
signed, not encrypted — a raw key does not belong there). Never persisted
server-side — not logged, not written to Postgres, not cached across
requests.

**Frontend state:** new `LlmSessionContext` (sibling to `AuthContext`),
holding `{ provider: string | null, apiKey: string | null }` in React state,
mirrored to `sessionStorage` under keys `shiruvox_llm_provider` /
`shiruvox_llm_key` (survives refresh, dies with the tab — closer to "expires"
than plain in-memory, still never `localStorage`, never sent anywhere but
the two headers above).

- `apiFetch` (`frontend/src/lib/api.ts:37`) gains a header-building step
  alongside the existing `Authorization: Bearer` one: read the two
  `sessionStorage` keys, attach as `X-LLM-Provider`/`X-LLM-Api-Key` only if
  set. Unset → no headers sent → server behaves exactly as today.
- `AuthContext.logout()` (`frontend/src/auth/AuthContext.tsx:22`) gets one
  added line: clear both `sessionStorage` keys. This is the entire
  "expires on logout" mechanism — no timers, no expiry field.
- **Login screen:** optional provider dropdown (`openai` / `anthropic` /
  `gemini` / `ollama`) + optional key input. Skippable — skipping leaves
  `LlmSessionContext` empty, identical to today's behavior.
- **Mid-session switcher:** same dropdown + key field, placed next to the
  existing `ThemeSwitch` in the sidebar (`Layout.tsx`), writable any time,
  writes straight through to context + `sessionStorage`.

**Backend resolution:** `backend/app/llm/registry.py`'s `get_provider()`
currently caches one instance per provider name in a module-level dict
(`_instances: dict[str, LLMProvider]`) — unsafe once two different users can
supply different keys for the same provider name (`"openai"`), since the
second user's request would silently reuse the first user's key-bound
instance.

Fix: `get_provider(name, api_key: str | None = None)` — when `api_key` is
given, construct and return an **uncached** instance built with that key,
bypassing `_instances` entirely; when absent, use the existing cached
instance (built from `.env`) exactly as today. Every call site threads the
`X-LLM-Api-Key` header value (via a FastAPI dependency, see below) through
as this new parameter.

**New dependency:** `backend/core/security/dependencies.py` gains
`get_session_llm_override(request: Request) -> tuple[str | None, str | None]`
reading the two headers, used alongside `get_current_user_id` at each call
site that currently does
`get_provider(resolve_provider_name(request_provider))` — chat send,
dual-learner, explanation/study generation, and the new OCR path (below).
Precedence: header override > existing per-request `provider` body param >
`resolve_provider_name`'s existing `.env`-default fallback. The existing
per-endpoint provider dropdown in `ChatPanel` keeps working unchanged; the
session default just becomes what pre-fills it client-side.

**Ollama recommendation:** new endpoint
`GET /api/v1/system/ollama-recommendation`. Server shells
`nvidia-smi --query-gpu=memory.total --format=csv,noheader`; missing binary
or non-zero exit (no NVIDIA GPU) is caught and treated as the lowest tier,
not an error. Static VRAM→model table:

| VRAM | Model |
|---|---|
| ≥ 24 GB | `qwen2.5:32b` |
| ≥ 12 GB | `qwen2.5:14b` |
| ≥ 8 GB, or no GPU detected | `phi4-mini:3.8b` (current default, per memory: [[ollama_quick_test_model]]) |

Response is a suggestion chip shown next to the Ollama option in both the
login screen and the sidebar switcher — never auto-selected, never
auto-pulled.

**Error handling:** an invalid/expired user-supplied key fails the
downstream provider call exactly as an invalid `.env` key would today — no
new error path, existing error propagation (surfaced to the calling
endpoint, then to the frontend's existing error toast/state) covers it.

## Architecture: vision-based OCR for image-only PDFs

**Trigger:** `backend/app/documents/service.py`'s `_extract_pages` — for
each page where `page.get_text()` returns empty/whitespace-only (the exact
condition already observed failing for image-only PDFs), fall back to
rendering that page to an image and transcribing it with a vision-capable
LLM, instead of leaving the page's text empty.

**Rendering:** `page.get_pixmap(dpi=150).tobytes("png")` (same API already
used elsewhere in this codebase for page rasterization) — 150 DPI matches
what was used during this thread's manual inspection of the user's actual
PDF and was legible for math/diagrams/watermarked pages.

**Transcription call:** extends `backend/app/llm/base.py`'s `ChatMessage`
dataclass (currently `{role: str, content: str}`, text-only) with an
optional `image: bytes | None = None` field. `LLMProvider.complete()`
implementations for the vision-capable providers (OpenAI, Anthropic,
Gemini) pass the image through to their respective vision-input APIs when
present; Ollama's implementation raises `NotSupportedError` if a vision
call is attempted against a non-vision local model (no image support
assumed for the local path — Ollama vision models exist but are out of
scope here; user's session provider choice governs this call the same as
any other, so if they've selected Ollama, OCR simply isn't available for
that session and the page is left empty, same as today's behavior).

Prompt (fixed, not user-configurable):
```
Transcribe this document page completely and exactly as written. Include
all text, mathematical notation (using LaTeX where applicable), and
pseudocode. Describe diagrams and figures in [brackets] at the point they
appear. Ignore watermarks. Output only the transcription, no commentary.
```

**Provider selection for OCR:** uses the same session-provider/BYOK
resolution as every other LLM call site (header override → server default),
per the "except embedding" / "applies to all tasks" requirement — no
separate OCR-specific provider setting.

**Failure mode:** if the vision call fails (no key configured for a
vision-capable provider, rate limit, network error), that page's text stays
empty and ingestion proceeds with whatever pages did succeed — matches
today's per-page tolerance in `_extract_pages`, no change to the
all-or-nothing document-level `"failed"` status logic already in
`_process_and_index`.

**Latency:** `upload`/`refresh_document` in
`backend/api/v1/documents/routes.py` are synchronous within the HTTP
request/response cycle (confirmed, no job queue exists) — a vision call per
image-only page adds real wall-clock time to the upload request. Accepted
as-is; no background job queue is in scope for this spec.

## Testing

- Backend: `registry.get_provider()` — with `api_key` given, returns two
  distinct instances across two calls (not cached); with `api_key` omitted,
  returns the same cached instance as today.
- Backend: `_extract_pages` — page with empty `get_text()` triggers the
  vision fallback exactly once per such page; page with real text never
  calls the vision path.
- Backend: Ollama-recommendation endpoint — unit test the VRAM-tier mapping
  function directly (mock `nvidia-smi` output strings for each tier, and a
  "command not found" case).
- Frontend: `apiFetch` header builder — attaches `X-LLM-Provider`/
  `X-LLM-Api-Key` only when both `sessionStorage` keys are set; omits them
  otherwise.
- Frontend: `logout()` clears both `sessionStorage` keys (existing token
  clear plus the two new ones).

## Global Constraints

- Provider/API key: `sessionStorage` only, client-side. Never
  `localStorage`, never a JWT claim, never persisted server-side, never
  logged.
- Embeddings always use `get_embedding_function()`, untouched by any
  provider header, in every call site.
- `get_provider()` cache is bypassed only when a caller-supplied API key is
  present; the no-key path is byte-for-byte today's behavior.
- Ollama recommendation is advisory only — no auto-pull, no auto-select.
- OCR vision prompt is the fixed string above — not user-configurable in
  this spec.
