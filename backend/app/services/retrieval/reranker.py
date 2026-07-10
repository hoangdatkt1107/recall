"""Cross-encoder reranker. Scores (query, passage) pairs jointly to reorder the
top candidates after fusion.

Backends, first that loads wins:
  1. FlagEmbedding.FlagReranker (bge-reranker-v2-m3)
  2. sentence_transformers.CrossEncoder
  3. disabled -> keep fusion order

Pulls in torch, so set RERANK_ENABLED=false to skip it. Loads lazily on the
first query unless RERANK_WARMUP=true.
"""

import logging

from ...config import get_settings

log = logging.getLogger(__name__)
settings = get_settings()

_model = None
_backend: str = ""  # "" (unloaded) | "flag" | "cross-encoder" | "disabled"

Hit = tuple


def _resolve_device() -> str:
    """Pick a device: explicit setting wins, else auto-detect (mps > cuda > cpu)."""
    dev = (settings.rerank_device or "").strip().lower()
    if dev:
        return dev
    try:
        import torch

        if torch.backends.mps.is_available():  # Apple Silicon
            return "mps"
        if torch.cuda.is_available():
            return "cuda"
    except Exception:
        pass
    return "cpu"


def _load() -> None:
    global _model, _backend
    if _model is not None or _backend == "disabled":
        return

    device = _resolve_device()
    model_name = settings.rerank_model

    try:
        from FlagEmbedding import FlagReranker

        _model = FlagReranker(model_name, use_fp16=False, device=device)
        _backend = "flag"
        log.info("Reranker loaded via FlagEmbedding: %s on %s", model_name, device)
        return
    except Exception as exc:
        log.info("FlagEmbedding unavailable (%s); trying CrossEncoder", exc)

    try:
        from sentence_transformers import CrossEncoder

        _model = CrossEncoder(model_name, device=device)
        _backend = "cross-encoder"
        log.info("Reranker loaded via CrossEncoder: %s on %s", model_name, device)
        return
    except Exception as exc:
        log.warning(
            "Reranker disabled - no backend available (%s). "
            "Install 'sentence-transformers' (and optionally 'FlagEmbedding'), "
            "or set RERANK_ENABLED=false to silence this.",
            exc,
        )
        _backend = "disabled"


def warmup() -> None:
    """Pre-load the model at startup (opt-in via RERANK_WARMUP)."""
    if settings.rerank_enabled:
        _load()


def _score(pairs: list[tuple[str, str]]) -> list[float]:
    if _backend == "flag":
        try:
            scores = _model.compute_score(
                pairs, batch_size=settings.rerank_batch_size, normalize=True
            )
        except TypeError:  # older FlagEmbedding without normalize/batch kwargs
            scores = _model.compute_score(pairs)
        if isinstance(scores, (int, float)):
            return [float(scores)]
        return [float(s) for s in scores]
    # CrossEncoder
    scores = _model.predict(
        pairs, batch_size=settings.rerank_batch_size, show_progress_bar=False
    )
    return [float(s) for s in scores]


def rerank(query: str, candidates: list[Hit], top_k: int) -> list[Hit]:
    """Reorder candidate (chunk, doc, score) tuples by cross-encoder relevance.

    Falls back to the incoming order (truncated to top_k) whenever reranking is
    disabled or unavailable, so callers never need to branch on config.
    """
    if not candidates:
        return []
    if not settings.rerank_enabled:
        return candidates[:top_k]

    _load()
    if _backend == "disabled":
        return candidates[:top_k]

    pairs = [(query, chunk.text) for chunk, _doc, _s in candidates]
    try:
        scores = _score(pairs)
    except Exception as exc:  # never let reranking break a chat request
        log.warning("Rerank failed (%s); falling back to fusion order", exc)
        return candidates[:top_k]

    scored = sorted(zip(candidates, scores), key=lambda x: x[1], reverse=True)
    return [(chunk, doc, float(score)) for (chunk, doc, _prev), score in scored[:top_k]]
