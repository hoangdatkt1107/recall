"""Knowledge graph: pairwise semantic similarity between documents.
"""

import math
import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..deps import get_current_user
from ..models import Document, GraphEdge, User
from ..schemas import GraphEdgeOut, GraphNode, GraphOut

router = APIRouter(prefix="/graph", tags=["graph"])

SIMILARITY_THRESHOLD = 0.55
MAX_EDGES_PER_NODE = 4


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    return dot / (na * nb) if na and nb else 0.0


@router.get("", response_model=GraphOut)
async def get_graph(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    docs = (
        await db.execute(
            select(Document.id, Document.title, Document.type).where(
                Document.user_id == user.id, Document.index_status == "indexed"
            )
        )
    ).all()
    nodes = [GraphNode(id=str(d.id), title=d.title, type=d.type) for d in docs]

    # Mean chunk embedding per document, computed inside Postgres
    rows = (
        await db.execute(
            text(
                "SELECT document_id, AVG(embedding)::text AS centroid "
                "FROM chunks WHERE user_id = :uid GROUP BY document_id"
            ),
            {"uid": str(user.id)},
        )
    ).all()
    centroids: dict[str, list[float]] = {
        str(r.document_id): [float(x) for x in r.centroid.strip("[]").split(",")]
        for r in rows
    }

    doc_ids = [n.id for n in nodes if n.id in centroids]
    edge_candidates: dict[str, list[tuple[float, str]]] = {d: [] for d in doc_ids}
    for i, a in enumerate(doc_ids):
        for b in doc_ids[i + 1 :]:
            sim = _cosine(centroids[a], centroids[b])
            if sim >= SIMILARITY_THRESHOLD:
                edge_candidates[a].append((sim, b))
                edge_candidates[b].append((sim, a))

    # Keep only each node's strongest links so the graph stays readable
    kept: set[tuple[str, str]] = set()
    for a, cands in edge_candidates.items():
        for sim, b in sorted(cands, reverse=True)[:MAX_EDGES_PER_NODE]:
            kept.add((min(a, b), max(a, b)))

    edges = []
    for a, b in kept:
        sim = _cosine(centroids[a], centroids[b])
        edges.append(GraphEdgeOut(source=a, target=b, weight=round(sim, 4)))

    parent: dict[str, str] = {n.id: n.id for n in nodes}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    degree: dict[str, int] = {n.id: 0 for n in nodes}
    for e in edges:
        parent[find(e.source)] = find(e.target)
        degree[e.source] += 1
        degree[e.target] += 1

    cluster_ids: dict[str, int] = {}
    for n in nodes:
        root = find(n.id)
        if root not in cluster_ids:
            cluster_ids[root] = len(cluster_ids)
        n.cluster = cluster_ids[root]
        n.degree = degree[n.id]

    # Refresh the optional cache table
    await db.execute(delete(GraphEdge).where(GraphEdge.user_id == user.id))
    for e in edges:
        db.add(
            GraphEdge(
                user_id=user.id,
                doc_a=uuid.UUID(e.source),
                doc_b=uuid.UUID(e.target),
                weight=e.weight,
            )
        )
    await db.commit()

    return GraphOut(nodes=nodes, edges=edges)
