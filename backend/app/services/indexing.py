"""Document indexing pipeline: extract -> chunk -> embed -> store in pgvector."""

import uuid

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Chunk, Document, File
from .chunking import chunk_units
from .embeddings import embed_texts
from .extraction import ExtractionError, extract_file, extract_note_text
from .storage import get_storage


async def reindex_document(db: AsyncSession, document_id: uuid.UUID) -> None:
    doc = await db.get(Document, document_id)
    if doc is None:
        return
    doc.index_status = "processing"
    doc.index_error = None
    await db.commit()

    try:
        # If the file was edited in the editor, index that content, not the raw file
        if doc.type == "file" and not doc.content:
            file = (
                await db.execute(
                    File.__table__.select().where(File.document_id == doc.id)
                )
            ).first()
            if file is None:
                raise ExtractionError("File record missing")
            async with get_storage().localize(file.path) as local_path:
                units = await extract_file(local_path)
            # Persist extracted/OCR text so it stays searchable
            await db.execute(
                File.__table__.update()
                .where(File.id == file.id)
                .values(ocr_text="\n\n".join(t for t, _ in units)[:500_000])
            )
        else:
            text = extract_note_text(doc.content)
            units = [(text, None)] if text else []

        pairs = chunk_units(units)
        # Replace previous chunks atomically with the new set
        await db.execute(delete(Chunk).where(Chunk.document_id == doc.id))

        if not pairs:
            doc.index_status = "empty"
            await db.commit()
            return

        embeddings = await embed_texts([t for t, _ in pairs])
        for (text, loc), emb in zip(pairs, embeddings):
            db.add(
                Chunk(
                    user_id=doc.user_id,
                    document_id=doc.id,
                    text=text,
                    embedding=emb,
                    loc=loc,
                )
            )
        doc.index_status = "indexed"
        await db.commit()
    except ExtractionError as e:
        await db.rollback()
        doc.index_status = "failed"
        doc.index_error = str(e)
        await db.commit()
    except Exception as e:  # embedding service down, etc.
        await db.rollback()
        doc.index_status = "failed"
        doc.index_error = f"Indexing error: {e}"
        await db.commit()
