# ShiruVox

A personal knowledge and study app that merges AudibleMind, chat_with_youtube, MindMap, AI-Notes and the Shiru voice assistant into one product.

Upload PDFs or YouTube links, chat with them, take notes, read AI explanations page by page, search across all your sources, and talk to a voice assistant that can look things up in them. A few standalone tools (audio player, video calls, AI pull request review, Markdown to PDF) live in the same app.

## Stack

- **Backend:** FastAPI (Python 3.11+), Postgres 18 (raw SQL, no ORM), ChromaDB (embedded vector store)
- **Frontend:** React 19, Vite, Tailwind v4, react-router-dom v7
- **LLM:** OpenAI by default, and the only provider offered in the UI. Anthropic, Gemini and Ollama adapters remain behind the same `LLMProvider` interface.
- **Embeddings:** OpenAI by default (`EMBEDDING_PROVIDER`), falling back to Ollama if the key is missing
- **Voice:** faster-whisper (speech to text) and Kokoro-82M (text to speech), each run as a separate local service

## Features

### Library and ingestion (`/sources`)

- Upload PDFs. Text is extracted and chunked page by page, and image-only pages are transcribed by a vision model.
- Add YouTube videos by URL. Captions are used when available. Otherwise the audio is downloaded and transcribed by the speech-to-text service (needs `ffmpeg` and the STT service running).
- Delete a source, or refresh it to re-process it.

### Source workspace

| Tab | PDFs | Videos | What it does |
|---|---|---|---|
| Chat | yes | yes | Streaming answers with page or timestamp citations |
| Notes | yes | yes | One note per source, autosaved, with dictation and PDF export |
| Tags | yes | | Tag documents |
| Study | yes | | Page image, extracted text, plain-language explanation and key terms for each page |
| Transcript | | yes | The video transcript |
| Explanation | | yes | The video split into topic blocks, each explained, with key terms |

Chat has a default tutor and three personas: Pranav (expert), Lucas (beginner) and Marcus (advanced). In dual-learner mode Lucas and Marcus take turns discussing the material. Conversations export to Markdown or PDF.

Study notes are generated while a PDF is being ingested. Video explanations are generated the first time you open the tab.

Retrieval is hybrid: a generated hypothetical answer (HyDE) drives vector search, which is merged with Postgres keyword search using reciprocal rank fusion.

### Voice assistant (`/voice`)

Click to talk. Your speech is transcribed, the reply streams in as text and is spoken back, and you can interrupt it. The assistant routes each request to a direct answer, a tool, or a multi-step plan, and keeps short-term and long-term memory per user.

| Tool | What it does | Needs |
|---|---|---|
| `query_documents` | Searches your own PDFs and videos | |
| `web_search` | DuckDuckGo by default; Tavily or SearXNG optional | |
| `deep_research` | Searches the web and summarises in the background | |
| `file_search` | Searches files in `VOICE_FILES_ROOT` | PDFs need PyMuPDF |
| `execute_code` | Runs Python or bash on the backend machine | See the warning below |
| `browse` | Opens a page in a real browser and reads it | Playwright |
| `analyze_image` | Answers questions about an image or PDF using OpenAI | PDFs need PyMuPDF |

The voice page needs both voice services running (see [Voice setup](#voice-setup)).

> **Warning:** `execute_code` is enabled by default and is not sandboxed. Code the model writes runs on the backend machine with the backend's permissions. Set `VOICE_CODE_EXEC_ENABLED=false` unless you trust everyone who can register and everything the assistant reads.

### Other pages

| Page | Route | What it does |
|---|---|---|
| Search | `/search` | Search across all your documents and videos |
| Audio Player | `/audio` | Upload audio files and play them at 0.5x to 2x speed |
| Meet Now | `/videocall` | Peer-to-peer video call and screen share, using a PeerJS room code or manual SDP copy and paste |
| Code Review | `/pr-review` | AI review of an Azure DevOps pull request. The access token stays in the browser tab and is never sent to the ShiruVox backend. |
| RAG Eval | `/eval` | Dashboard for the retrieval evaluation results |
| MD 2 PDF | `/markdown-to-pdf` | Markdown editor with live preview, Mermaid diagrams, document themes, headers and footers, and PDF export |

### App-wide

- Email and password accounts with JWT auth
- Automatic logout after two hours of inactivity, with a warning first
- Light, dark and system themes
- Optional per-session OpenAI API key, entered in the sidebar. It applies to chat, PDF upload and refresh, study notes and video explanations. Voice, code review, dictation cleanup and embeddings use the server's configuration.
- Dictation uses the browser's Web Speech API and then cleans up the text with the LLM. It only works in browsers that support that API, and the browser decides where the audio is processed.

## Setup

### 1. Prerequisites

- Python 3.11+ and Node 20+
- Postgres 18 running locally, with a `shiruvox` database
- An OpenAI API key (chat, embeddings and image-only PDF pages use it by default)
- `ffmpeg` on `PATH`, only for YouTube videos without captions

### 2. Configure the environment

`.env` files are not committed. Create them from the examples:

```
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
```

In `backend/.env`, set `DATABASE_URL` for your Postgres, replace `JWT_SECRET`, and set `OPENAI_API_KEY`. All other settings and their defaults are in [`backend/core/config/settings.py`](backend/core/config/settings.py).

Changing `EMBEDDING_PROVIDER` after you have added sources breaks search over them, because the stored vectors come from the old model.

### 3. Install and migrate the backend

```
cd backend
pip install -e ".[dev]"
python -m migrations.apply
```

`python -m migrations.reset` wipes the database and rebuilds the schema. It deletes all data.

The `dev` extra includes the test tools and PyMuPDF, which the voice assistant needs to read PDFs through `file_search` and `analyze_image`. PyMuPDF has its own licence terms (AGPL or commercial), and PDF ingestion does not use it.

### 4. Start the backend

```
cd backend
uvicorn main:app --reload
```

Runs on `http://localhost:8000`.

### 5. Start the frontend

```
cd frontend
npm install
npm run dev
```

Runs on `http://localhost:5173`. Register an account, add a PDF or a YouTube URL, and open it.

## Voice setup

The backend expects speech to text on port 8101 and text to speech on port 8102.

**Local processes with an NVIDIA GPU:**

```
cd backend
pip install torch --index-url https://download.pytorch.org/whl/cu128
pip install -r services/tts/requirements.txt
pip install -r services/stt/requirements.txt
pip install nvidia-cublas-cu12 nvidia-cudnn-cu12
python scripts/start_voice_services.py
```

**Docker with an NVIDIA GPU** (needs nvidia-container-toolkit):

```
docker compose -f docker-compose.voice.yml up --build
```

**CPU only:** install the two requirements files, then start each service in its own terminal:

```
cd backend/services/stt
uvicorn app:app --port 8101
```

```
cd backend/services/tts
uvicorn app:app --port 8102
```

Models download on first use. On Windows, Smart App Control can block the native libraries these packages load; the comments in [`backend/services/stt/requirements.txt`](backend/services/stt/requirements.txt) explain it.

### Optional extras

```
cd backend
pip install -e ".[voice-extra]"
playwright install chromium
```

This enables the `browse` tool and a local microphone and speaker client:

```
cd backend
python scripts/voice_cli.py --user-id <user id>
```

The "Hey Shiru" wake word applies only to this local client, and only if you point `VOICE_WAKE_WORD_MODEL_PATH` at a wake word model (none is included). Without one, the microphone is always listening while the client runs.

## OCR

PDF text is extracted per page with pypdfium2, pdfminer.six, pdfplumber and pypdf. Pages with no text layer are sent to a vision LLM, one call per page, and a failed page does not fail the whole document.

A self-hosted PaddleOCR-VL container (`docker-compose.ocr.yml`) is still in the repo, but `app/ocr/selection.py` never selects it, so no GPU or Docker is needed for OCR. `docker-compose.gpu-services.yml` starts the voice and OCR containers together if you re-enable it.

## RAG evaluation

Retrieval and answer quality are measured on a 156-question benchmark with faithfulness, context
precision, context recall and answer relevancy, viewable in the app at `/eval`. Main finding:
dropping HyDE halves latency (12.7 s to 6.7 s) with no measurable quality loss. Method, results,
limitations and how to reproduce are in [`eval/README.md`](eval/README.md).

## Tests

> **Warning:** the backend tests truncate the tables in whatever database `DATABASE_URL` points to. Point it at a scratch database before running them.

```
cd backend
python -m pytest
```

Many backend tests call real services (Postgres, and an LLM or embedding provider), so they need those available and may use API credit.

```
cd frontend
npm run test
npm run build
```

## Known limitations

- Voice always uses OpenAI with the server's key, whatever is selected in the sidebar. `VOICE_VISION_MODEL` is currently unused.
- `file_search` reads one shared folder, so every user of the same server searches the same files.
- A reply is generated in full before the voice assistant starts streaming it, which adds delay.
- Global search runs retrieval once per source, so it slows down as the library grows.

## Repo layout

```
backend/
  app/<module>/          domain logic: services, repositories, schemas
  api/v1/<module>/       request, response and routes
  core/                  config, database, logging, security, utilities
  migrations/            SQL migrations
  services/              standalone STT and TTS services
  scripts/               voice service launcher and local voice client
  tests/
eval/                    RAG evaluation harness, dataset and results
frontend/src/
  pages/                 route-level views
  components/            workspace panels, layout, UI primitives
  lib/                   API clients, audio and export helpers
docs/
  PROJECT_STATUS.md      early development notes (last updated 2026-09-17)
  superpowers/           design specs and implementation plans
```
