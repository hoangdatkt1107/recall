"""Embeddings via Gemini (cloud) or Ollama BGE-M3 (local dev).

Cloud uses gemini-embedding-001 at 768 dims. Docs and queries use different
task types (RETRIEVAL_DOCUMENT vs RETRIEVAL_QUERY). Keep one model per index.
"""

import httpx

from ..config import get_settings

settings = get_settings()

_OLLAMA_BATCH = 32
_GEMINI_BATCH = 100  # batchEmbedContents accepts up to 100 requests per call


async def _embed_ollama(texts: list[str]) -> list[list[float]]:
    results: list[list[float]] = []
    async with httpx.AsyncClient(timeout=120) as client:
        for i in range(0, len(texts), _OLLAMA_BATCH):
            batch = texts[i : i + _OLLAMA_BATCH]
            resp = await client.post(
                f"{settings.ollama_base_url}/api/embed",
                json={"model": settings.embedding_model, "input": batch},
            )
            resp.raise_for_status()
            results.extend(resp.json()["embeddings"])
    return results


async def _embed_gemini(texts: list[str], task_type: str) -> list[list[float]]:
    if not settings.gemini_api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is not set - required for embeddings on the cloud build."
        )
    model = settings.embedding_model
    url = (
        f"{settings.gemini_base_url}/models/{model}:batchEmbedContents"
        f"?key={settings.gemini_api_key}"
    )
    results: list[list[float]] = []
    async with httpx.AsyncClient(timeout=120) as client:
        for i in range(0, len(texts), _GEMINI_BATCH):
            batch = texts[i : i + _GEMINI_BATCH]
            body = {
                "requests": [
                    {
                        "model": f"models/{model}",
                        "content": {"parts": [{"text": text}]},
                        "taskType": task_type,
                        "outputDimensionality": settings.embedding_dim,
                    }
                    for text in batch
                ]
            }
            resp = await client.post(url, json=body)
            resp.raise_for_status()
            for emb in resp.json()["embeddings"]:
                results.append(emb["values"])
    return results


async def embed_texts(
    texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT"
) -> list[list[float]]:
    if not texts:
        return []
    if settings.embedding_provider == "gemini":
        return await _embed_gemini(texts, task_type)
    return await _embed_ollama(texts)


async def embed_query(text: str) -> list[float]:
    return (await embed_texts([text], task_type="RETRIEVAL_QUERY"))[0]
