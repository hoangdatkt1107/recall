import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..deps import get_current_user
from ..models import Document, File, User
from ..schemas import (
    DocumentCreateIn,
    DocumentDetailOut,
    DocumentOut,
    DocumentUpdateIn,
    SearchResultOut,
)
from ..services.jobs import enqueue_reindex
from .folders import get_owned_folder, user_folder_paths
from .workspaces import get_owned_workspace

router = APIRouter(prefix="/documents", tags=["documents"])


async def get_owned_document(document_id: uuid.UUID, db: AsyncSession, user: User) -> Document:
    doc = await db.get(Document, document_id)
    if doc is None or doc.user_id != user.id:
        raise HTTPException(404, "Document not found")
    return doc


@router.get("", response_model=list[DocumentOut])
async def list_documents(
    workspace_id: uuid.UUID | None = None,
    folder_id: str | None = None,  # UUID, "root" (top level only), or absent (all)
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Document).where(Document.user_id == user.id)
    if workspace_id is not None:
        stmt = stmt.where(Document.workspace_id == workspace_id)
    if folder_id == "root":
        stmt = stmt.where(Document.folder_id.is_(None))
    elif folder_id:
        try:
            stmt = stmt.where(Document.folder_id == uuid.UUID(folder_id))
        except ValueError:
            raise HTTPException(400, "Invalid folder_id")
    rows = await db.scalars(stmt.order_by(Document.updated_at.desc()))
    return list(rows)


@router.get("/search", response_model=list[SearchResultOut])
async def search_documents(
    q: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Fast lookup by title or extracted content (case-insensitive substring)."""
    q = q.strip()
    if len(q) < 2:
        return []
    pattern = f"%{q}%"
    rows = (
        await db.execute(
            select(Document, File.ocr_text)
            .outerjoin(File, File.document_id == Document.id)
            .where(
                Document.user_id == user.id,
                Document.title.ilike(pattern) | File.ocr_text.ilike(pattern),
            )
            .order_by(Document.updated_at.desc())
            .limit(20)
        )
    ).all()
    paths = await user_folder_paths(db, user.id)
    results = []
    for doc, ocr_text in rows:
        snippet = None
        if ocr_text and q.lower() in ocr_text.lower():
            pos = ocr_text.lower().index(q.lower())
            start = max(0, pos - 60)
            snippet = ("…" if start else "") + ocr_text[start : pos + 90].replace("\n", " ") + "…"
        results.append(
            SearchResultOut(
                id=doc.id,
                title=doc.title,
                type=doc.type,
                folder_id=doc.folder_id,
                folder_path=paths.get(doc.folder_id, "") if doc.folder_id else "",
                snippet=snippet,
            )
        )
    return results


@router.post("", response_model=DocumentOut, status_code=201)
async def create_document(
    body: DocumentCreateIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await get_owned_workspace(body.workspace_id, db, user)
    if body.folder_id is not None:
        await get_owned_folder(body.folder_id, db, user)
    doc = Document(
        user_id=user.id,
        workspace_id=body.workspace_id,
        folder_id=body.folder_id,
        title=body.title,
        type="note",
        content=[],
        index_status="empty",
    )
    db.add(doc)
    await db.commit()
    return doc


@router.get("/{document_id}", response_model=DocumentDetailOut)
async def get_document(
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    doc = await get_owned_document(document_id, db, user)
    if doc.type == "file" and not doc.content:
        # First open in the editor: turn extracted text into editable blocks
        from ..models import File
        from ..services.extraction import ExtractionError, extract_file, text_to_blocks
        from ..services.storage import get_storage

        record = await db.scalar(select(File).where(File.document_id == doc.id))
        if record is not None:
            try:
                async with get_storage().localize(record.path) as local_path:
                    units = await extract_file(local_path)
                text = "\n\n".join(t for t, _ in units)
                record.ocr_text = text[:500_000]
                doc.content = text_to_blocks(text)
                await db.commit()
                await db.refresh(doc)
                enqueue_reindex(doc.id)
            except ExtractionError:
                pass  
    return doc


@router.patch("/{document_id}", response_model=DocumentOut)
async def update_document(
    document_id: uuid.UUID,
    body: DocumentUpdateIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    doc = await get_owned_document(document_id, db, user)
    content_changed = False
    if body.title is not None:
        doc.title = body.title
    if body.content is not None:
        # Edits apply to the extracted-text copy; the original upload is untouched
        doc.content = body.content
        content_changed = True
    if body.move_to_root:
        doc.folder_id = None
    elif body.folder_id is not None:
        await get_owned_folder(body.folder_id, db, user)
        doc.folder_id = body.folder_id
    await db.commit()
    await db.refresh(doc)
    if content_changed:
        enqueue_reindex(doc.id)
    return doc


@router.delete("/{document_id}", status_code=204)
async def delete_document(
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from ..models import File
    from ..services.storage import get_storage

    doc = await get_owned_document(document_id, db, user)
    files = (await db.scalars(select(File).where(File.document_id == doc.id))).all()
    storage = get_storage()
    for f in files:
        await storage.delete(f.path)
    await db.delete(doc)  # cascades to blocks/files/chunks rows
    await db.commit()
