import re
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..db import get_db
from ..deps import get_current_user
from ..models import Document, File, User
from ..schemas import FileOut
from ..services.extraction import ALLOWED_EXTS
from ..services.jobs import enqueue_reindex
from ..services.storage import get_storage
from .documents import get_owned_document
from .folders import get_owned_folder
from .workspaces import get_owned_workspace

router = APIRouter(prefix="/files", tags=["files"])
settings = get_settings()

_SAFE_NAME = re.compile(r"[^A-Za-z0-9._ -]")


def _sanitize_name(name: str) -> str:
    name = Path(name).name  
    name = _SAFE_NAME.sub("_", name).strip(". ")
    return name[:200] or "upload"


@router.post("", response_model=FileOut, status_code=201)
async def upload_file(
    file: UploadFile,
    workspace_id: uuid.UUID,
    folder_id: uuid.UUID | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await get_owned_workspace(workspace_id, db, user)
    if folder_id is not None:
        await get_owned_folder(folder_id, db, user)

    original_name = _sanitize_name(file.filename or "upload")
    ext = Path(original_name).suffix.lower()
    if ext not in ALLOWED_EXTS:
        raise HTTPException(
            400, f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTS))}"
        )

    max_bytes = settings.max_upload_mb * 1024 * 1024
    # Read the upload fully (capped) so it can go straight to object storage
    data = bytearray()
    while chunk := await file.read(1024 * 1024):
        data.extend(chunk)
        if len(data) > max_bytes:
            raise HTTPException(413, f"File exceeds {settings.max_upload_mb} MB limit")
    size = len(data)

    # Opaque storage key (also the local path for the local backend)
    key = f"{user.id}/{uuid.uuid4().hex}{ext}"
    await get_storage().save(key, bytes(data))

    doc = Document(
        user_id=user.id,
        workspace_id=workspace_id,
        folder_id=folder_id,
        title=original_name,
        type="file",
        index_status="pending",
    )
    db.add(doc)
    await db.flush()
    record = File(
        user_id=user.id,
        document_id=doc.id,
        original_name=original_name,
        path=key,
        mime=file.content_type or "application/octet-stream",
        size_bytes=size,
    )
    db.add(record)
    await db.commit()

    enqueue_reindex(doc.id)
    return record


@router.get("", response_model=list[FileOut])
async def list_files(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    rows = await db.scalars(
        select(File).where(File.user_id == user.id).order_by(File.created_at.desc())
    )
    return list(rows)


@router.get("/{file_id}/download")
async def download_file(
    file_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    record = await db.get(File, file_id)
    if record is None or record.user_id != user.id:
        raise HTTPException(404, "File not found")
    data = await get_storage().read_bytes(record.path)
    return Response(
        content=data,
        media_type=record.mime,
        headers={"Content-Disposition": f'attachment; filename="{record.original_name}"'},
    )


@router.get("/by-document/{document_id}/text")
async def get_extracted_text(
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await get_owned_document(document_id, db, user)
    record = await db.scalar(select(File).where(File.document_id == document_id))
    if record is None:
        raise HTTPException(404, "File not found")
    return {"ocr_text": record.ocr_text or ""}
