# ShiruVox

Consolidated personal knowledge/study app — merges AudibleMind, chat_with_youtube, MindMap, AI-Notes, and the shiru voice assistant into one product.

Upload PDFs or YouTube links, chat with them (single persona or dual-learner mode), take notes, get per-page AI explanations, tag documents, and search across all your sources. Voice (STT/TTS) is built but not yet wired to a live runtime — see [Voice](#voice-parked).

## Stack

- **Backend**: FastAPI (Python 3.11), Postgres 18 (raw SQL, no ORM), ChromaDB (vector store)
- **LLM providers**: OpenAI is the only provider exposed in the UI and the server default (chat, vision OCR, and embeddings all use it). Anthropic/Gemini/Ollama still exist behind the same `LLMProvider` interface and registry, just hidden from the UI — not deleted, in case they're needed again.
- **Frontend**: React 19 + Vite + Tailwind v4 + react-router-dom v7

## Features

| Feature | Status |
|---|---|
| Auth (register/login, JWT) | done |
| Document upload (PDF) + list | done |
| YouTube ingestion + list | done |
| Chat — single persona, streaming (SSE) | done |
| Chat — dual-learner mode | done |
| Chat history + Markdown export | done |
| Notes (per-source, autosave) | done |
| Document tags | done |
| Study — per-page AI explanation + key terms | done |
| Global search | done |
| Voice (STT/TTS, agent orchestrator, tools, memory) | backend built, no live runtime / no frontend UI — parked |

## Setup

### 1. Prerequisites
- Postgres 18 running locally, with a `shiruvox` database created
- An OpenAI API key — required. Chat, vision-based OCR (image-only PDF pages), and embeddings all default to OpenAI.
- Python 3.11, Node 20+

### 2. Configure environment
Both `backend/.env` and `frontend/.env` already exist with working local defaults — no hardcoded values live in code, everything routes through `core/config.py` (backend) / `import.meta.env` (frontend). Adjust `backend/.env` if your Postgres credentials differ. Set `OPENAI_API_KEY` — required for the default setup. `ANTHROPIC_API_KEY`/`GEMINI_API_KEY` and Ollama are only needed if you re-expose those providers in the UI (see LLM providers above).

### 3. Apply migrations
```
cd backend
python -m migrations.apply
```
To wipe everything and rebuild the schema from scratch instead (destructive — drops all rows, safe to re-run anytime): `python -m migrations.reset`.

### 4. Start backend
```
cd backend
uvicorn main:app --reload
```
Runs on `http://localhost:8000`.

### 5. Start frontend
```
cd frontend
npm install
npm run dev
```
Runs on `http://localhost:5173`.

### 6. Use it
Open `http://localhost:5173` → register → upload a PDF or paste a YouTube URL → open it → chat, take notes, tag it, browse per-page explanations under the Study tab, or use Search to look across everything.

## Voice (parked)

Backend voice subsystem (WebSocket session, agent router/planner, tool registry, STT/TTS clients, short/long-term memory) is fully implemented but the live STT/TTS runtime setup is parked — not urgent, revisit later. Resume-state for both the local-GPU path and the Docker+WSL2 path is documented in `docs/PROJECT_STATUS.md`. No frontend voice UI exists yet either.

Docker is used only for the STT/TTS model containers (`backend/services/stt`, `backend/services/tts`) — backend/Postgres/Chroma/Ollama stay plain local dev. Requires an NVIDIA GPU + nvidia-docker.

```
docker compose -f docker-compose.voice.yml up --build
```

## OCR

Text extraction uses `core/utils/pdf_extractor.py` (pypdfium2/pdfminer.six/pdfplumber/pypdf — no PyMuPDF, license reasons), per page. Image-only pages (scanned pages with no text layer) are transcribed via a vision LLM call (OpenAI by default, or your session's chosen provider) — one call per image-only page, tolerant of individual page failures. A self-hosted PaddleOCR-VL-1.6 container (`docker-compose.ocr.yml`) still exists in the codebase but is not currently selected by `app/ocr/selection.py` — it added a second, GPU-dependent failure mode with no benefit now that the pipeline is OpenAI-only. No Docker/GPU setup is required for OCR.

### Run voice + OCR containers together (optional, unused by default)

Both are GPU containers with non-conflicting ports (8100/8101/8102), so they can run from one compose file instead of two separate commands. Note the OCR container isn't wired up by default (see above) — this is only useful if you re-enable `paddleocr_vl` in `app/ocr/selection.py`.

```
docker compose -f docker-compose.gpu-services.yml up --build
```

## RAG evaluation

Retrieval and answer quality are measured on a 156-question benchmark with faithfulness, context
precision, context recall and answer relevancy, viewable in the app at `/eval`. Main finding:
dropping HyDE halves latency (12.7 s to 6.7 s) with no measurable quality loss. Method, results,
limitations and how to reproduce are in [`eval/README.md`](eval/README.md).

## Repo layout

```
backend/
  app/<module>/        constant, enum, schema, repository, service
  api/v1/<module>/     request, response, routes
  migrations/           SQL migrations, applied via migrations.apply; migrations.reset wipes+rebuilds from scratch
eval/                   RAG eval harness: corpus, dataset, runner, judge rubric, results
frontend/
  src/pages/            route-level views
  src/components/       ChatPanel, NotesPanel, TagsPanel, StudyPanel, Layout
  src/lib/api.ts         typed API client
docs/
  PROJECT_STATUS.md      living status doc
  superpowers/plans/     phase implementation plans
```
