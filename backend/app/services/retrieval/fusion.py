"""Reciprocal Rank Fusion (RRF).

Merges ranked lists by rank position only (no score scaling): each item scores
sum(1 / (k + rank)) across lists, with k=60 from the original RRF paper. Items
are fused by chunk.id, which the shared DB session dedupes exactly.
"""

from ...models import Chunk, Document

Hit = tuple[Chunk, Document, float]


def reciprocal_rank_fusion(*ranked_lists: list[Hit], k: int = 60) -> list[Hit]:
    scores: dict = {}
    items: dict = {}
    for ranked in ranked_lists:
        for rank, (chunk, doc, _score) in enumerate(ranked):
            key = chunk.id
            scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank + 1)
            items.setdefault(key, (chunk, doc))
    ordered = sorted(scores, key=lambda key: scores[key], reverse=True)
    return [(items[key][0], items[key][1], scores[key]) for key in ordered]
