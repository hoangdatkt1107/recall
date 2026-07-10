from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from .config import get_settings
from .db import engine, init_db
from .routers import (
    auth,
    chat,
    documents,
    files,
    folders,
    graph,
    settings as settings_router,
    workspaces,
)
from .services.jobs import start_worker, stop_worker

app_settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    if app_settings.rerank_enabled and app_settings.rerank_warmup:
        # Opt-in: load the cross-encoder now so the first chat isn't slow.
        from .services.retrieval import warmup

        warmup()
    start_worker()
    yield
    await stop_worker()
    await engine.dispose()


app = FastAPI(title="Smart Knowledge Workspace API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=app_settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(workspaces.router)
app.include_router(folders.router)
app.include_router(documents.router)
app.include_router(files.router)
app.include_router(chat.router)
app.include_router(settings_router.router)
app.include_router(graph.router)


@app.get("/health")
async def health():
    status: dict = {"api": "ok"}
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        status["database"] = "ok"
    except Exception as e:
        status["database"] = f"error: {e}"
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            resp = await client.get(f"{app_settings.ollama_base_url}/api/tags")
            resp.raise_for_status()
            models = [m["name"] for m in resp.json().get("models", [])]
            status["ollama"] = "ok"
            status["ollama_models"] = models
    except Exception as e:
        status["ollama"] = f"error: {e}"
    return status
