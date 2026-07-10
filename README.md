# Recall

A self-hosted second brain. Upload documents and notes, then search and chat
over them with cited answers. Runs on FastAPI, Next.js, and pgvector, with local
Ollama or Google Gemini.

Built from `Smart_Knowledge_Workspace_Build_Prompt.pdf` (spec v1.0), with a few
deliberate changes noted at the end.

For a full walkthrough of the stack, data model, request flows, and deployment,
see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Features

- **Auth and workspaces**: register/login with argon2id and rotating JWT refresh
  tokens. Every query is scoped to the logged-in user.
- **Notion-style notes**: BlockNote block editor, autosaved as JSON and indexed
  for RAG.
- **File uploads with OCR**: PDF, DOCX, TXT, CSV, MD, and images. Images are
  OCR'd with Tesseract (eng+vie) into searchable text. Heavy work runs on a
  background queue, one job at a time, so it never starves generation.
- **RAG chat with citations**: chunks are embedded with BGE-M3 (EN+VI) into
  pgvector. Answers stream token by token and cite the exact file and passage.
  Ask in English or Vietnamese and the reply follows your question's language,
  even over a mixed-language collection.
- **Choice of AI provider**: local Ollama (free, private) by default, or Google
  Gemini with your own API key (encrypted at rest, never shown again). Both go
  through one OpenAI-compatible client, so switching needs no redeploy.
- **Knowledge graph**: a force-directed view of related documents; click a node
  to open it.
- **English UI** behind a single `en.json` i18n layer.

## Architecture

```
Next.js frontend (:3000)  --REST / SSE-->  FastAPI (:8000)
                                             |-- Ollama (qwen3:8b chat, bge-m3 embeddings)
                                             |-- Gemini API (optional, user key)
                                             |-- Tesseract OCR (eng+vie)
                                             |
                                             v
                                    PostgreSQL + pgvector (:5432)
```

## Local development (macOS, Apple Silicon)

Prerequisites: Docker Desktop, Node 20+, Python 3.12+, and native
[Ollama](https://ollama.com).

```bash
# 1. Database
docker compose up -d

# 2. Ollama models (chat + embeddings)
ollama pull qwen3:8b
ollama pull bge-m3

# 3. Optional: Tesseract for image OCR
brew install tesseract tesseract-lang

# 4. Backend
cd backend
cp ../.env.example .env        # edit secrets for anything non-local
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --reload --port 8000

# 5. Frontend
cd ../frontend
cp .env.local.example .env.local
npm install
npm run dev                    # http://localhost:3000
```

Health check: `curl http://localhost:8000/health` should return `api`,
`database`, and `ollama` as `ok`.

## Using Gemini instead of Ollama

1. Get a free API key at https://aistudio.google.com.
2. In the app, open Settings, pick Google Gemini, paste the key, and save.
3. The key is encrypted at rest (Fernet, via `SECRETS_ENC_KEY`) and never
   returned to the client. The model name is configurable (default
   `gemini-2.5-flash`; free-tier models change, so check the current list).

## Deployment

Two paths are included:

- **Azure (Gemini + Blob + Postgres Flexible)**: see [DEPLOY_AZURE.md](DEPLOY_AZURE.md).
  Runs on Container Apps with scale-to-zero and fits the student free tier.
- **Oracle Cloud Always Free + Vercel** (self-hosted, keeps Ollama local):

```bash
git clone <this repo> && cd <repo>/deploy
cp ../.env.example .env    # set POSTGRES_PASSWORD, JWT_SECRET, REFRESH_SECRET,
                           # SECRETS_ENC_KEY, FRONTEND_ORIGIN
# edit nginx.conf with your domain, then get certs: certbot --standalone
docker compose -f docker-compose.prod.yml up -d --build
docker exec skw-ollama ollama pull qwen3:8b
docker exec skw-ollama ollama pull bge-m3
```

Import `frontend/` into Vercel and set
`NEXT_PUBLIC_API_URL=https://api.yourdomain.com`.

On the free ARM box, CPU inference runs an 8B model at roughly 5-8 tokens/sec.
Responses stream, so the UI stays responsive; drop to `qwen3:4b` or Gemini when
you need more speed. OCR and embedding jobs are serialized, so they never run at
the same time as generation.

## Changes from the spec

| Spec | This build | Reason |
|---|---|---|
| BGE-M3 via sentence-transformers | BGE-M3 via Ollama embed API | Same model without the ~2 GB torch install, with free Metal/GPU acceleration and one runtime to operate. |
| PaddleOCR (Tesseract fallback) | Tesseract eng+vie | PaddleOCR wheels are heavy and fragile on ARM. Extraction lives in one module (`services/extraction.py`), so PaddleOCR can be swapped back in without touching callers. |
| `doc_blocks` table (row per block) | `documents.content` JSONB | BlockNote loads and saves the whole document JSON; per-block rows add write amplification with no query benefit for a personal workspace. |
| Auth.js / Better Auth | FastAPI-native auth | The backend is Python. Same guarantees, implemented directly: argon2id, short-lived access JWT, rotated refresh tokens hashed at rest, session invalidation on password change. |
| Celery / external queue | In-process asyncio queue | Serialized heavy jobs without the Redis/Celery ops burden on a single box. |
| (not specified) | Rate limiting on auth and chat | Simple in-memory sliding window. |

## Project layout

```
backend/app/
  main.py            FastAPI app, CORS, /health
  config.py          env-driven settings
  models.py          SQLAlchemy tables (every row carries user_id)
  security.py        argon2id, JWT, refresh rotation
  routers/           auth, workspaces, documents, files, chat, settings, graph
  services/
    llm.py           provider abstraction (Ollama or Gemini)
    embeddings.py    BGE-M3 via Ollama, or Gemini
    extraction.py    PDF/DOCX/TXT/CSV/image(OCR) to text units
    chunking.py      sentence-aware chunks with overlap and source loc
    indexing.py      extract, chunk, embed, store in pgvector
    jobs.py          background job queue (serialized)
    rag.py           retrieval plus grounded bilingual prompt and citations
frontend/src/
  app/               login, register, /app (docs, doc/[id], files, chat, graph, settings)
  components/        NoteEditor (BlockNote), GraphView (force graph)
  lib/               API client (auto token refresh), i18n (en.json), types
deploy/              Azure script, Oracle Cloud compose, nginx (SSE-safe), Dockerfiles
```
# recall
