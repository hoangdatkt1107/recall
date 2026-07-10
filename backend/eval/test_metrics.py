"""Smoke tests for retrieval_metrics. Run with pytest, or directly: python test_metrics.py"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from retrieval_metrics import (  
    hit_at_k,
    mrr,
    precision_at_k,
    recall_at_k,
    relevance_flags,
    summarize,
)


def test_hit_at_k():
    assert hit_at_k([False, True, False], 3) == 1.0
    assert hit_at_k([False, True, False], 1) == 0.0
    assert hit_at_k([], 5) == 0.0


def test_mrr():
    assert mrr([False, False, True]) == 1 / 3
    assert mrr([True, False]) == 1.0
    assert mrr([False, False]) == 0.0


def test_precision_at_k():
    assert precision_at_k([True, True, False, False], 2) == 1.0
    assert precision_at_k([True, False, False, False], 4) == 0.25
    assert precision_at_k([True], 0) == 0.0


def test_recall_at_k():
    titles = ["Q3 2024 Invoice", "Annual Report", "Meeting Notes"]
    assert recall_at_k(titles, ["invoice"], 3) == 1.0
    assert recall_at_k(titles, ["invoice", "report"], 3) == 1.0
    assert recall_at_k(titles, ["invoice"], 1) == 1.0  
    assert recall_at_k(titles, ["nonexistent"], 3) == 0.0
    assert recall_at_k(titles, [], 3) == 0.0


def test_relevance_flags():
    titles = ["Alpha doc", "Beta doc", "Gamma"]
    assert relevance_flags(titles, ["beta"]) == [False, True, False]


def test_summarize():
    out = summarize([{"a": 1.0, "b": 0.0}, {"a": 0.0, "b": 1.0}])
    assert out == {"a": 0.5, "b": 0.5}
    assert summarize([]) == {}


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print(f"ok  {fn.__name__}")
    print(f"\nAll {len(fns)} metric tests passed.")
