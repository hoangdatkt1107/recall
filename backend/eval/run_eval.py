""" python -m eval.run_eval --user you@example.com --dataset eval/eval_dataset.json
python -m eval.run_eval --user-id <uuid> --dataset eval/eval_dataset.json --k 3 5 10
"""

from __future__ import annotations
import argparse
import asyncio
import json
import uuid
from pathlib import Path
from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal
from app.models import User
from app.services.retrieval.hybrid import hybrid_retrieve
from app.services.retrieval.vector import vector_search

from .retrieval_metrics import (
    hit_at_k,
    mrr,
    precision_at_k,
    recall_at_k,
    relevance_flags,
    summarize,
)


def _load_dataset(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    queries = data["queries"] if isinstance(data, dict) else data
    cleaned = []
    for q in queries:
        question = q.get("question", "").strip()
        expected = q.get("expected_doc_titles") or []
        if question and expected:
            cleaned.append({"question": question, "expected": expected})
    return cleaned


async def _resolve_user_id(db, user: str | None, user_id: str | None) -> uuid.UUID:
    if user_id:
        return uuid.UUID(user_id)
    if user:
        uid = await db.scalar(select(User.id).where(User.email == user))
        if uid is None:
            raise SystemExit(f"No user with email {user!r}")
        return uid
    raise SystemExit("Pass --user <email> or --user-id <uuid>")


async def _titles_vector(db, uid, question, fetch_k) -> list[str]:
    hits = await vector_search(db, uid, question, fetch_k)
    return [doc.title for _c, doc, _s in hits]


async def _titles_hybrid(db, uid, question, fetch_k) -> list[str]:
    hits = await hybrid_retrieve(db, uid, question, top_k=fetch_k)
    return [doc.title for _c, doc, _s in hits]


def _metrics_for(titles: list[str], expected: list[str], ks: list[int]) -> dict:
    rel = relevance_flags(titles, expected)
    out: dict = {}
    for k in ks:
        out[f"recall@{k}"] = recall_at_k(titles, expected, k)
        out[f"hit@{k}"] = hit_at_k(rel, k)
        out[f"precision@{k}"] = precision_at_k(rel, k)
    out["mrr"] = mrr(rel)
    return out


def _print_table(vec: dict, hyb: dict) -> None:
    cols = list(vec.keys())
    name_w = max(len(c) for c in cols) + 2
    print(f"\n{'metric':<{name_w}}{'vector':>10}{'hybrid':>10}{'delta':>10}")
    print("-" * (name_w + 30))
    for c in cols:
        v, h = vec[c], hyb[c]
        delta = h - v
        mark = "+" if delta > 1e-9 else ("-" if delta < -1e-9 else " ")
        print(f"{c:<{name_w}}{v:>10.3f}{h:>10.3f}{delta:>9.3f}{mark}")


async def main() -> None:
    ap = argparse.ArgumentParser(description="Retrieval eval: vector vs hybrid")
    ap.add_argument("--user", help="user email")
    ap.add_argument("--user-id", help="user UUID (overrides --user)")
    ap.add_argument("--dataset", default="eval/eval_dataset.json", help="path to dataset JSON")
    ap.add_argument("--k", nargs="+", type=int, default=[3, 5, 10], help="cutoffs to report")
    args = ap.parse_args()

    settings = get_settings()
    ks = sorted(set(args.k))
    fetch_k = max(ks)

    dataset = _load_dataset(Path(args.dataset))
    if not dataset:
        raise SystemExit(f"No usable queries in {args.dataset} (need question + expected_doc_titles)")

    print(
        f"Eval config: keyword_enabled={settings.keyword_enabled} "
        f"rerank_enabled={settings.rerank_enabled} model={settings.rerank_model}"
    )
    print(f"{len(dataset)} queries · cutoffs k={ks}\n")

    per_query_vec: list[dict] = []
    per_query_hyb: list[dict] = []

    async with SessionLocal() as db:
        uid = await _resolve_user_id(db, args.user, args.user_id)
        for i, item in enumerate(dataset, 1):
            q, expected = item["question"], item["expected"]
            vt = await _titles_vector(db, uid, q, fetch_k)
            ht = await _titles_hybrid(db, uid, q, fetch_k)
            mv = _metrics_for(vt, expected, ks)
            mh = _metrics_for(ht, expected, ks)
            per_query_vec.append(mv)
            per_query_hyb.append(mh)
            flag = "" if mh["mrr"] >= mv["mrr"] else "  (regression)"
            print(f"[{i:>2}/{len(dataset)}] mrr vec={mv['mrr']:.2f} hyb={mh['mrr']:.2f}{flag}  {q[:60]}")

    _print_table(summarize(per_query_vec), summarize(per_query_hyb))


if __name__ == "__main__":
    asyncio.run(main())
