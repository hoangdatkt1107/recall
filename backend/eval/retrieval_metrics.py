from __future__ import annotations

from statistics import mean


def hit_at_k(rel: list[bool], k: int) -> float:
    return 1.0 if any(rel[:k]) else 0.0


def mrr(rel: list[bool]) -> float:
    for i, is_rel in enumerate(rel, start=1):
        if is_rel:
            return 1.0 / i
    return 0.0


def precision_at_k(rel: list[bool], k: int) -> float:
    """Fraction of the top-k results that are relevant"""
    if k <= 0:
        return 0.0
    top = rel[:k]
    return sum(top) / len(top) if top else 0.0


def recall_at_k(titles: list[str], expected_substrings: list[str], k: int) -> float:
    if not expected_substrings:
        return 0.0
    top = [(t or "").lower() for t in titles[:k]]
    found = sum(1 for sub in expected_substrings if any(sub.lower() in t for t in top))
    return found / len(expected_substrings)


def relevance_flags(titles: list[str], expected_substrings: list[str]) -> list[bool]:
    """Map ranked titles -> per-rank relevance booleans against expected substrings"""
    subs = [s.lower() for s in expected_substrings]
    return [any(s in (t or "").lower() for s in subs) for t in titles]


def summarize(per_query: list[dict]) -> dict:
    if not per_query:
        return {}
    keys = per_query[0].keys()
    return {key: mean(q[key] for q in per_query) for key in keys}
