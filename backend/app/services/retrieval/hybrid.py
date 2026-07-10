"""Orchestrates the hybrid retrieval pipeline: vector + keyword -> RRF -> rerank."""

import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from ...config import get_settings
from ...models import Chunk, Document
from .fusion import reciprocal_rank_fusion
from .keyword import keyword_search
from .reranker import rerank
from .vector import vector_search

log = logging.getLogger(__name__)
settings = get_settings()

Hit = tuple[Chunk, Document, float]


async def hybrid_retrieve(
    db: AsyncSession,
    user_id: uuid.UUID,
    query: str,
    *,
    top_k: int | None = None,
    fetch_k: int | None = None,
) -> list[Hit]:
    """Return the top top_k (chunk, document, score) after fusion + rerank.

    Stages (each toggleable via settings): vector search + keyword search,
    both over-fetching fetch_k, then RRF merge, then cross-encoder rerank.
    """
    top_k = top_k or settings.retrieval_top_k
    fetch_k = fetch_k or settings.retrieval_fetch_k

    vec = await vector_search(db, user_id, query, fetch_k)
    kw = await keyword_search(db, user_id, query, fetch_k) if settings.keyword_enabled else []

    merged = reciprocal_rank_fusion(vec, kw) if kw else vec
    candidates = merged[: settings.rerank_candidates]

    final = rerank(query, candidates, top_k)

    log.info(
        "hybrid_retrieve: vector=%d keyword=%d merged=%d candidates=%d final=%d",
        len(vec),
        len(kw),
        len(merged),
        len(candidates),
        len(final),
    )
    return final
