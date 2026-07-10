"""Hybrid retrieval pipeline (Tier 1 upgrade).

v1: single-vector cosine top-k.
v2: vector + keyword search -> RRF fusion -> cross-encoder rerank -> top-k

Each stage toggles via settings, so the pipeline degrades back to v1 behavior
(e.g. RERANK_ENABLED=false, KEYWORD_ENABLED=false).
"""

from .hybrid import hybrid_retrieve
from .vector import vector_search
from .keyword import keyword_search
from .fusion import reciprocal_rank_fusion
from .reranker import rerank, warmup

__all__ = [
    "hybrid_retrieve",
    "vector_search",
    "keyword_search",
    "reciprocal_rank_fusion",
    "rerank",
    "warmup",
]
