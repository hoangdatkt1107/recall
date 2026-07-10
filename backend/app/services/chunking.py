"""Sentence-aware chunking with overlap.

Chunking strategy drives answer quality more than the model does: keep chunks
coherent (split on sentence/paragraph boundaries) and carry a precise source
location for citations.
"""

import re

from ..config import get_settings

settings = get_settings()

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?。？！])\s+|\n{2,}")


def split_text(text: str, loc: dict | None = None) -> list[tuple[str, dict | None]]:
    """Split one text unit (a page, a paragraph group...) into overlapping chunks."""
    text = text.strip()
    if not text:
        return []
    size, overlap = settings.chunk_size, settings.chunk_overlap

    sentences = [s.strip() for s in _SENTENCE_SPLIT.split(text) if s.strip()]
    chunks: list[str] = []
    current = ""
    for sent in sentences:
        # Hard-split pathological sentences longer than a whole chunk
        while len(sent) > size:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(sent[:size])
            sent = sent[size - overlap :]
        if len(current) + len(sent) + 1 > size and current:
            chunks.append(current)
            current = current[-overlap:] if overlap else ""
        current = f"{current} {sent}".strip()
    if current:
        chunks.append(current)

    return [(c, loc) for c in chunks]


def chunk_units(units: list[tuple[str, dict | None]]) -> list[tuple[str, dict | None]]:
    """Chunk a list of (text, loc) units, e.g. PDF pages, keeping loc per chunk."""
    out: list[tuple[str, dict | None]] = []
    for text, loc in units:
        out.extend(split_text(text, loc))
    return out
