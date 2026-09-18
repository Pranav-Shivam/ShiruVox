# Session-Scoped LLM Provider (BYOK) + Vision-Based OCR — Design

## Goal

Two related features, one spec (share the same provider-resolution plumbing):

1. Let a user pick which LLM provider (OpenAI / Anthropic / Gemini / Ollama)
   powers their session, optionally with their own API key, at login or any
   time after — no storage, expires on logout. Falls back to the server's
   `.env` key when the user supplies none.
2. Fix image-only PDFs (scanned pages, no text layer) currently failing
   ingestion by transcribing them with a vision model instead of
   traditional OCR (Tesseract benchmarks near-zero on math/diagrams).
   Primary engine: self-hosted **PaddleOCR-VL-1.6** (`PaddlePaddle/
   PaddleOCR-VL-1.6`, Apache 2.0, ~1.2B params — 0.9B vision encoder +
   ERNIE-4.5-0.3B decoder — current #1 on OmniDocBench v1.6 at 96.33%
   overall, ahead of GPT-4o, Gemini-2.5-Pro, and every other open model
   checked, including the previously-considered Unlimited-OCR at 93.92%).
   Fits an 8GB GPU — confirmed against the user's actual machine (RTX
   4060, 8GB VRAM). Falls back to the session-provider vision LLM
   (OpenAI/Anthropic/Gemini vision input) when no GPU is available to
   run it.

   Runner-up considered: MinerU2.5-Pro (95.75%, similar size, Apache 2.0
   + minor non-commercial-scale terms) — documented here as the fallback
   choice if PaddleOCR-VL-1.6's vLLM integration hits a snag during
   implementation, per research dated 2026-09-18.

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

## Architecture: hybrid vision OCR for image-only PDFs

**Trigger:** `backend/app/documents/service.py`'s `_extract_pages` — for
each page where `page.get_text()` returns empty/whitespace-only (the exact
condition already observed failing for image-only PDFs), fall back to
rendering that page to an image and transcribing it, instead of leaving the
page's text empty.

**Rendering:** `page.get_pixmap(dpi=150).tobytes("png")` (same API already
used elsewhere in this codebase for page rasterization) — 150 DPI matches
what was used during this thread's manual inspection of the user's actual
PDF and was legible for math/diagrams/watermarked pages.

**Engine selection (per document, decided once at ingestion start):**

1. Call the existing nvidia-smi check (same helper as the Ollama
   recommendation endpoint). GPU detected → attempt the local PaddleOCR-VL
   service (below); no GPU, or the service isn't reachable → session-
   provider vision LLM (below).
2. Reachability check: a short-timeout (2s) HTTP call to the local OCR
   service's health/models endpoint before committing to it for the whole
   document — avoids a slow per-page timeout cascade if the container isn't
   running.

**Primary engine — self-hosted PaddleOCR-VL-1.6:**

- New `docker-compose.ocr.yml`, mirroring the existing
  `docker-compose.voice.yml` GPU-container pattern: one service running
  vLLM (official recipe at recipes.vllm.ai/PaddlePaddle/PaddleOCR-VL-1.6)
  serving `PaddlePaddle/PaddleOCR-VL-1.6`, exposing an OpenAI-compatible
  chat-completions endpoint with image input, on a fixed local port
  (`8100`). Confirmed to fit the user's 8GB RTX 4060 (checked via
  `nvidia-smi` on 2026-09-18) — no GPU upsizing needed for local dev.
- Backend gains `backend/app/ocr/client.py` — a thin OpenAI-compatible HTTP
  client pointed at `http://localhost:8100`, independent of
  `app/llm/registry.py` (this is a dedicated single-purpose OCR engine, not
  a general chat provider, so it does not go through session-provider/BYOK
  resolution at all).
- Multi-page PDFs are sent as a single multi-image call (one image per
  page in one request) rather than one call per page, to bound latency on
  longer documents.
- **Cloud deployment (future, not this spec's implementation scope, noted
  for portability):** the same vLLM container image runs unchanged on
  Azure AKS (GPU node pool, image pushed to ACR — e.g. `NC4as T4 v3` at
  ~$0.53/hr) or AWS EKS (`g4dn.xlarge`, T4, ~$0.526/hr) — a T4-class 16GB
  card comfortably covers this model on either cloud, no A10/A100 needed.
  Pin the vLLM image's CUDA/driver version explicitly on whichever cloud
  is used; don't assume it matches the node image's driver by default.

**Fallback engine — session-provider vision LLM:** extends
`backend/app/llm/base.py`'s `ChatMessage` dataclass (currently
`{role: str, content: str}`, text-only) with an optional
`image: bytes | None = None` field. `LLMProvider.complete()`
implementations for the vision-capable providers (OpenAI, Anthropic,
Gemini) pass the image through to their respective vision-input APIs when
present; Ollama's implementation raises `NotSupportedError` for a vision
call (no local vision-model support in scope — if the user's session
provider is Ollama and no GPU-hosted PaddleOCR-VL is available either,
the page is left empty, same as today's behavior). Uses the same
session-provider/BYOK resolution as every other LLM call site (header
override → server default), per the "except embedding" / "applies to all
tasks" requirement — this fallback path only, not the primary engine.

Shared prompt (fixed, not user-configurable, used verbatim by both
engines):
```
Transcribe this document page completely and exactly as written. Include
all text, mathematical notation (using LaTeX where applicable), and
pseudocode. Describe diagrams and figures in [brackets] at the point they
appear. Ignore watermarks. Output only the transcription, no commentary.
```

**Failure mode:** if the chosen engine's call fails (service down mid-
request, no key configured for the fallback's vision-capable provider,
rate limit, network error), that page's text stays empty and ingestion
proceeds with whatever pages did succeed — matches today's per-page
tolerance in `_extract_pages`, no change to the all-or-nothing document-
level `"failed"` status logic already in `_process_and_index`. No
mid-document retry from the primary engine to the fallback — the engine
choice is made once per document, per the selection step above.

**Latency:** `upload`/`refresh_document` in
`backend/api/v1/documents/routes.py` are synchronous within the HTTP
request/response cycle (confirmed, no job queue exists) — an OCR call adds
real wall-clock time to the upload request either way. The primary
engine's single multi-image call keeps this bounded even for longer
documents; the fallback engine's cost still scales per page. Accepted
as-is; no background job queue is in scope for this spec.

## Testing

- Backend: `registry.get_provider()` — with `api_key` given, returns two
  distinct instances across two calls (not cached); with `api_key` omitted,
  returns the same cached instance as today.
- Backend: `_extract_pages` — page with empty `get_text()` triggers OCR
  exactly once per such page; page with real text never calls either
  engine.
- Backend: engine-selection step — GPU present + local OCR service
  reachable → PaddleOCR-VL chosen; GPU present + service unreachable →
  falls back to vision LLM; no GPU → falls back to vision LLM directly
  (mock both the nvidia-smi check and the health-check HTTP call).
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
  this spec, and identical across both OCR engines.
- PaddleOCR-VL (`app/ocr/client.py`) never goes through
  `app/llm/registry.py`'s session-provider/BYOK resolution — it is a
  dedicated local OCR engine, not a general chat provider. Only the
  fallback path uses session-provider resolution.
- Engine choice for OCR is decided once per document at ingestion start,
  never re-decided mid-document.
