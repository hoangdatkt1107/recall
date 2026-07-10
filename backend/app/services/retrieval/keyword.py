"""Lexical retrieval via Postgres full-text search.

Complements dense vectors for exact tokens (filenames, acronyms, codes, names).
Uses the 'simple' config (no stemming) so EN and VI tokens behave the same,
matching the GIN index that init_db() builds on to_tsvector('simple', text).
"""

import re
import uuid

from sqlalchemy import func, literal_column, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Chunk, Document

Hit = tuple[Chunk, Document, float]

_WORD = re.compile(r"\w+", re.UNICODE)

# Must be a SQL literal, not a bind param, or Postgres won't use the GIN index.
_SIMPLE = literal_column("'simple'")

# 'simple' doesn't remove stopwords, so we strip common EN+VI function words
# ourselves; otherwise a query like "where is my IELTS test" matches half the corpus.
_STOPWORDS = frozenset(
    # English
    "a an the is are was were be been being am of to in on at for with and or but "
    "my me i you your our their his her it its this that these those what which who "
    "whom where when why how do does did can could should would will shall may might "
    "about from into as by so if then than there here out up down over under again "
    "not no yes all any some each more most other into".split()
    # Vietnamese
    + "là và của có cho các những một để được trong với về khi thì mà nào gì ở từ này "
    "đó ra vào lên cũng đã đang sẽ bị cần ai sao thế nói điều rất quá theo cái".split()
)


def build_tsquery(query: str) -> str | None:
    """Turn free text into a lenient OR tsquery of *content* tokens.

    e.g. "Where is my Q3 invoice?" -> "q3 | invoice".

    Tokens are ``\\w+`` only (letters/digits/underscore, Unicode-aware), so the
    result is always safe to feed to ``to_tsquery`` - no operator characters leak
    through. Single-character tokens and common EN/VI stopwords are dropped.
    Returns None when nothing content-bearing remains (keyword search is skipped
    and retrieval falls back to the dense vector leg only).
    """
    tokens = [
        t for t in (w.lower() for w in _WORD.findall(query))
        if len(t) > 1 and t not in _STOPWORDS
    ]
    if not tokens:
        return None
    # De-dup, preserve order; OR so partial term matches still rank.
    return " | ".join(dict.fromkeys(tokens))


async def keyword_search(
    db: AsyncSession, user_id: uuid.UUID, query: str, k: int
) -> list[Hit]:
    """Return (chunk, document, ts_rank) ordered by lexical rank desc."""
    tsq = build_tsquery(query)
    if not tsq:
        return []

    tsvector = func.to_tsvector(_SIMPLE, Chunk.text)
    tsquery = func.to_tsquery(_SIMPLE, tsq)  # tsq stays a bind param (safe: \w tokens only)
    rank = func.ts_rank_cd(tsvector, tsquery)

    rows = (
        await db.execute(
            select(Chunk, Document, rank.label("rank"))
            .join(Document, Document.id == Chunk.document_id)
            .where(Chunk.user_id == user_id, tsvector.op("@@")(tsquery))
            .order_by(rank.desc())
            .limit(k)
        )
    ).all()
    return [(chunk, doc, float(r)) for chunk, doc, r in rows]
