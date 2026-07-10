"""Dense vector retrieval over pgvector (cosine similarity).

Used both as one leg of the hybrid pipeline and as the baseline in the eval harness.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Chunk, Document
from ..embeddings import embed_query

Hit = tuple[Chunk, Document, float]


async def vector_search(
    db: AsyncSession, user_id: uuid.UUID, query: str, k: int
) -> list[Hit]:
    """Return (chunk, document, similarity) ordered by cosine similarity desc.

    similarity = 1 - cosine_distance. Always scoped to user_id.
    """
    q_emb = await embed_query(query)
    distance = Chunk.embedding.cosine_distance(q_emb)
    rows = (
        await db.execute(
            select(Chunk, Document, distance.label("dist"))
            .join(Document, Document.id == Chunk.document_id)
            .where(Chunk.user_id == user_id)
            .order_by(distance)
            .limit(k)
        )
    ).all()
    return [(chunk, doc, 1.0 - dist) for chunk, doc, dist in rows]
