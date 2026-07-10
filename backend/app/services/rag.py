"""RAG core: retrieve top chunks for a question, build a grounded prompt.

Retrieval is cross-lingual (BGE-M3 matches EN and VI); the reply language is
enforced in the system prompt. The actual hybrid retrieval lives in
services.retrieval; retrieve() here is a thin wrapper over it.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Chunk, Document
from .retrieval import hybrid_retrieve

SYSTEM_PROMPT = """You are a knowledge assistant answering questions from the user's private document collection.

Rules:
- Answer ONLY from the numbered context passages and the document inventory below. If they do not contain the answer, say you could not find it in the documents - do not invent facts.
- Cite sources inline with bracketed numbers matching the passages, e.g. [1], [2].
- If the user asks WHERE a document/file is, or which documents they have, answer from the document inventory: give the document's name and its folder path (folder paths look like /Work/CVs; documents at the top level have no folder). The UI turns your citations into clickable links, so also cite the passage number of that document when one is available.
- Detect the language of the user's question and answer in that SAME language (English or Vietnamese). The context passages may be in a different language than the question - that is fine, still answer in the question's language.
- Be concise and factual."""


@dataclass
class Citation:
    index: int
    document_id: str
    document_title: str
    loc: dict | None
    snippet: str
    folder_id: str | None = None
    folder_path: str = ""

    def as_dict(self) -> dict:
        return {
            "index": self.index,
            "document_id": self.document_id,
            "document_title": self.document_title,
            "loc": self.loc,
            "snippet": self.snippet,
            "folder_id": self.folder_id,
            "folder_path": self.folder_path,
        }


async def retrieve(
    db: AsyncSession, user_id: uuid.UUID, question: str
) -> list[tuple[Chunk, Document, float]]:
    """Return (chunk, document, score) - hybrid retrieval, always filtered by user_id.

    The score is the reranker's relevance score when reranking is on, otherwise
    the fusion / cosine score. Ordering is what matters downstream; the absolute
    value is only surfaced for debugging.
    """
    return await hybrid_retrieve(db, user_id, question)


MAX_INVENTORY = 80


def build_messages(
    question: str,
    retrieved: list[tuple[Chunk, Document, float]],
    history: list[dict] | None = None,
    folder_paths: dict[uuid.UUID, str] | None = None,
    inventory: list[tuple[str, str]] | None = None,  # (title, folder_path)
) -> tuple[list[dict], list[Citation]]:
    folder_paths = folder_paths or {}
    citations: list[Citation] = []
    context_parts: list[str] = []
    for i, (chunk, doc, _sim) in enumerate(retrieved, start=1):
        path = folder_paths.get(doc.folder_id, "") if doc.folder_id else ""
        loc_str = f" ({chunk.loc})" if chunk.loc else ""
        in_folder = f' in folder "{path}"' if path else ""
        context_parts.append(f"[{i}] From \"{doc.title}\"{in_folder}{loc_str}:\n{chunk.text}")
        citations.append(
            Citation(
                index=i,
                document_id=str(doc.id),
                document_title=doc.title,
                loc=chunk.loc,
                snippet=chunk.text[:300],
                folder_id=str(doc.folder_id) if doc.folder_id else None,
                folder_path=path,
            )
        )

    context = "\n\n".join(context_parts) if context_parts else "(no relevant passages found)"

    inventory_block = ""
    if inventory:
        lines = [
            f"- {title} - {path or '(top level)'}"
            for title, path in inventory[:MAX_INVENTORY]
        ]
        inventory_block = (
            "\n\nDocument inventory (all the user's documents and their folders):\n"
            + "\n".join(lines)
        )

    messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]
    if history:
        messages.extend(history[-6:])  # short rolling window of prior turns
    messages.append(
        {
            "role": "user",
            "content": f"Context passages:\n\n{context}{inventory_block}\n\n---\n\nQuestion: {question}",
        }
    )
    return messages, citations
