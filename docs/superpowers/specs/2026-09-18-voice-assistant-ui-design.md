# Voice Assistant UI — Design Spec

Date: 2026-09-18

## Problem

`backend/app/voice/` (orchestrator, agents, tools, session, memory) and the mounted
WebSocket route `backend/api/v1/voice/routes.py` (`/api/v1/voice/stream`) are fully
built. The GPU-accelerated STT/TTS Docker containers (`localhost:8101`/`8102`) are
verified working end-to-end (health checks pass, GPU passthrough confirmed via
`nvidia-container-toolkit` in WSL2). Nothing in the frontend talks to any of this —
`grep` for `voice`/`websocket`/`8101`/`8102` in `frontend/src` returns zero matches.
The only mic-related frontend code is `DictationButton.tsx`, which uses the browser's
own Web Speech API and never touches the backend voice stack at all.

This spec covers building the missing frontend: a page that lets a logged-in user
talk to the voice assistant via real microphone audio, see a live transcript, and
hear the assistant's spoken reply.

## Backend contract (read from source, not assumed)

WebSocket: `GET/WS /api/v1/voice/stream?token=<jwt>`
(`backend/core/security/dependencies.py:19-31` — browsers can't set WS headers, so
auth travels as a query param, not `Authorization: Bearer`. Same JWT already stored
under `TOKEN_KEY` in `localStorage`, per `frontend/src/lib/dictationApi.ts:27`.)

Client → server messages (`backend/api/v1/voice/routes.py:62-78`):
- `{type: "audio", pcm16: <base64>}` — raw 16kHz mono PCM16, one message per
  complete utterance (server calls `stt.transcribe(raw, sample_rate=16000)` once
  per message — there is no incremental/streaming STT on this route).
- `{type: "text", text: <string>}` — bypasses STT, feeds the orchestrator directly.
- `{type: "barge_in"}` — publishes `SPEECH_STARTED`, used to interrupt.

Server → client messages:
- `{type: "transcript", text}` — STT result echoed back before the orchestrator runs.
- `{type: "thinking"}` — orchestrator started processing.
- `{type: "token", token}` — one streamed token of the assistant's reply.
- `{type: "audio", sample_rate, pcm16: <base64>}` — one TTS chunk (raw PCM16, not a
  file), sent per orchestrator-emitted `TTS_CHUNK` event (roughly per sentence).
- `{type: "tts_finished"}` — no more audio chunks coming for this turn.

Known backend gap (not being fixed here, just documented so the UI doesn't assume
otherwise): if `stt.transcribe()` or `tts.synthesize()` raises `VoiceServiceError`,
the server logs a warning and silently drops that piece (`routes.py:41-43,71-73`) —
no `type: "error"` message exists on this route. A failed transcription or a failed
TTS chunk is invisible to the client today.

## Decisions (confirmed with user during brainstorming)

1. **Real microphone audio**, not a text-input fallback — this is the point of the
   feature; a text-only v1 would exercise the LLM/TTS half but skip the STT
   container entirely.
2. **Click-to-talk**, not continuous/VAD-triggered listening — matches the backend
   contract (one `audio` message per utterance, no incremental streaming) and
   matches the already-resolved architecture note in
   `docs/superpowers/plans/2026-09-17-phase3-voice-subsystem.md`: shiru's real
   browser client is click-to-talk; wake-word/VAD only apply to a separate
   local-CLI transport, not this WebSocket route.
3. **New full page** (`/voice`), not a floating widget — matches the existing
   pattern (`/sources`, `/search`, `/audio`, `/videocall`, `/pr-review` are all
   full pages with a `Layout` nav entry); avoids overlay/z-index/cross-page-state
   complexity a widget would need.

## Components

### `frontend/src/lib/voiceSocket.ts`
Thin WebSocket wrapper. Builds the URL from the same `VITE_API_BASE_URL` origin
`dictationApi.ts` uses (swap `http(s)` → `ws(s)`, path `/voice/stream`, append
`?token=`). Exposes `connect()`, `send(msg)`, `onMessage(callback)`, `close()`. No
business logic — just framing the socket lifecycle.

### `frontend/src/lib/audio/micRecorder.ts`
Push-to-talk capture:
- `start()`: `navigator.mediaDevices.getUserMedia({audio: true})` →
  `AudioContext` → `AudioWorkletNode` accumulates Float32 samples into a buffer
  (`ScriptProcessorNode` is deprecated; `AudioWorkletNode` is the current API and
  has no functional downside here).
- `stop()`: downsamples the accumulated buffer to 16kHz mono, converts Float32 →
  Int16 PCM, base64-encodes it, returns the string. Caller sends it as
  `{type: "audio", pcm16}`.
- Mic permission denial surfaces as a thrown error, caught by the page component
  and shown inline (same pattern `DictationButton.tsx:123-126` already uses for
  speech-recognition errors).

### `frontend/src/lib/audio/pcmPlayer.ts`
TTS playback queue:
- `enqueue(base64Pcm16, sampleRate)`: decodes to an `AudioBuffer`, pushes onto an
  internal queue, plays sequentially on one shared `AudioContext` so chunks don't
  overlap or cut off mid-sentence.
- `stop()`: clears the queue and stops any in-flight playback — called on
  barge-in.

### `frontend/src/pages/VoiceAssistant.tsx`
- Connects the socket on mount, closes on unmount.
- Mic button, three states: idle / recording / assistant-speaking. Visual
  language matches `DictationButton`.
  - Idle → click: `micRecorder.start()`.
  - Recording → click: `micRecorder.stop()`, send the resulting `audio` message.
  - Assistant-speaking → click: `pcmPlayer.stop()` + send `{type: "barge_in"}`,
    then immediately `micRecorder.start()` (interrupt-and-talk-over in one click).
- Transcript view: chat-style bubbles.
  - `transcript` message → new user bubble.
  - `token` messages append to the current streaming assistant bubble (create one
    on the first token after a `thinking` event, close it on `tts_finished`).
  - `thinking` → small inline "…" indicator between turns.
- `audio` (server→client) messages are handed to `pcmPlayer.enqueue()`.

### Routing
- `App.tsx`: add `<Route path="/voice" element={<ProtectedRoute><VoiceAssistant /></ProtectedRoute>} />`, same shape as the existing routes.
- `Layout.tsx`: add a `NavLink to="/voice"` labeled "Voice", same shape as the existing five nav links.

## Error handling

- Mic permission denied: inline message, mic button disabled with a title
  explaining why (mirrors `DictationButton`'s "Mic unavailable" state).
- WebSocket disconnects unexpectedly: show a small inline "Disconnected" notice;
  no auto-reconnect in v1 (session state lives server-side per-connection in
  `VoiceSession`, and a fresh connection means a fresh session either way — an
  auto-reconnect wouldn't restore anything and would add complexity for no
  benefit).
- Backend-side STT/TTS failures are silent by design on the current backend route
  (see "Known backend gap" above) — not solved by this UI change. A dropped
  transcript or missing audio chunk will just look like the assistant didn't
  respond to that one utterance.

## Explicitly out of scope

- Fixing the backend's silent STT/TTS failure handling (would need a
  `{type: "error"}` message added to `routes.py` — a backend change, not a
  frontend one; flagging it, not doing it here).
- Transcript persistence across page reloads — `VoiceSession` is created fresh
  per WebSocket connection server-side, so client-side persistence would be
  cosmetic only.
- Wake-word / VAD / always-listening mode — explicitly not part of this
  WebSocket transport per the Phase 3 plan.
- Any change to `backend/app/voice/` or `backend/api/v1/voice/routes.py` — this
  spec is frontend-only; the backend contract is treated as fixed.

## Testing

- `frontend/src/__tests__/VoiceAssistant.test.tsx`, matching the existing
  `VideoCall.test.tsx` pattern: mock `WebSocket` and `getUserMedia`.
  - Clicking the mic button while idle calls `getUserMedia` and transitions to
    recording state.
  - Clicking again while recording sends one `{type: "audio", pcm16}` message
    shaped correctly (base64 string present).
  - An incoming `{type: "transcript", text}` renders a user bubble with that text.
  - Incoming `{type: "token"}` messages accumulate into one assistant bubble.
  - Incoming `{type: "audio", ...}` triggers `pcmPlayer.enqueue` (mocked).
