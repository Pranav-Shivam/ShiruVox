# ShiruVox

Consolidated personal knowledge/study app — merges AudibleMind, chat_with_youtube, MindMap, AI-Notes, and the shiru voice assistant into one product.

Upload PDFs or YouTube links, chat with them (single persona or dual-learner mode), take notes, get per-page AI explanations, tag documents, and search across all your sources. Voice (STT/TTS) is built but not yet wired to a live runtime — see [Voice](#voice-parked).

## Stack

- **Backend**: FastAPI (Python 3.11), Postgres 18 (raw SQL, no ORM), ChromaDB (vector store)
- **LLM providers**: OpenAI, Anthropic, Gemini, Ollama (local-first, default) — behind one `LLMProvider` interface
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
- [Ollama](https://ollama.com) installed (local LLM, no cloud key required)
- Python 3.11, Node 20+

### 2. Configure environment
Both `backend/.env` and `frontend/.env` already exist with working local defaults — no hardcoded values live in code, everything routes through `core/config.py` (backend) / `import.meta.env` (frontend). Adjust `backend/.env` if your Postgres credentials differ, or add cloud LLM API keys (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`) if you want those providers — none are required, Ollama works out of the box.

### 3. Apply migrations
```
cd backend
python -m migrations.apply
```

### 4. Pull the default local model
```
ollama pull phi4-mini:3.8b
```

### 5. Start backend
```
cd backend
uvicorn main:app --reload
```
Runs on `http://localhost:8000`.

### 6. Start frontend
```
cd frontend
npm install
npm run dev
```
Runs on `http://localhost:5173`.

### 7. Use it
Open `http://localhost:5173` → register → upload a PDF or paste a YouTube URL → open it → chat, take notes, tag it, browse per-page explanations under the Study tab, or use Search to look across everything.

## Voice (parked)

Backend voice subsystem (WebSocket session, agent router/planner, tool registry, STT/TTS clients, short/long-term memory) is fully implemented but the live STT/TTS runtime setup is parked — not urgent, revisit later. Resume-state for both the local-GPU path and the Docker+WSL2 path is documented in `docs/PROJECT_STATUS.md`. No frontend voice UI exists yet either.

Docker is used only for the STT/TTS model containers (`backend/services/stt`, `backend/services/tts`) — backend/Postgres/Chroma/Ollama stay plain local dev. Requires an NVIDIA GPU + nvidia-docker.

```
docker compose -f docker-compose.voice.yml up --build
```

## OCR (optional)

Image-only PDFs (scanned pages with no text layer) are transcribed by a self-hosted PaddleOCR-VL-1.6 container when a GPU is available, falling back to your session's chosen LLM provider's vision input otherwise. Requires an NVIDIA GPU + nvidia-docker; skip this entirely and the fallback path covers it.

```
docker compose -f docker-compose.ocr.yml up
```

### Run voice + OCR together

Both are GPU containers with non-conflicting ports (8100/8101/8102), so they can run from one compose file instead of two separate commands:

```
docker compose -f docker-compose.gpu-services.yml up --build
```

## Repo layout

```
backend/
  app/<module>/        constant, enum, schema, repository, service
  api/v1/<module>/     request, response, routes
  migrations/           SQL migrations, applied via migrations.apply
frontend/
  src/pages/            route-level views
  src/components/       ChatPanel, NotesPanel, TagsPanel, StudyPanel, Layout
  src/lib/api.ts         typed API client
docs/
  PROJECT_STATUS.md      living status doc
  superpowers/plans/     phase implementation plans
```
