import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..deps import get_current_user
from ..models import Document, Folder, User
from ..schemas import FolderCreateIn, FolderOut, FolderUpdateIn
from .workspaces import get_owned_workspace

router = APIRouter(prefix="/folders", tags=["folders"])


async def get_owned_folder(folder_id: uuid.UUID, db: AsyncSession, user: User) -> Folder:
    folder = await db.get(Folder, folder_id)
    if folder is None or folder.user_id != user.id:
        raise HTTPException(404, "Folder not found")
    return folder


def build_folder_paths(folders: list[Folder]) -> dict[uuid.UUID, str]:
    """Map folder id -> '/Parent/Child' path (Finder-style)."""
    by_id = {f.id: f for f in folders}
    paths: dict[uuid.UUID, str] = {}

    def path_of(fid: uuid.UUID) -> str:
        if fid in paths:
            return paths[fid]
        folder = by_id[fid]
        if folder.parent_id and folder.parent_id in by_id:
            result = f"{path_of(folder.parent_id)}/{folder.name}"
        else:
            result = f"/{folder.name}"
        paths[fid] = result
        return result

    for f in folders:
        path_of(f.id)
    return paths


async def user_folder_paths(db: AsyncSession, user_id: uuid.UUID) -> dict[uuid.UUID, str]:
    folders = (await db.scalars(select(Folder).where(Folder.user_id == user_id))).all()
    return build_folder_paths(list(folders))


async def _is_descendant(
    db: AsyncSession, user: User, candidate: uuid.UUID, ancestor: uuid.UUID
) -> bool:
    """True if `candidate` is `ancestor` itself or sits anywhere below it."""
    seen: set[uuid.UUID] = set()
    current: uuid.UUID | None = candidate
    while current is not None and current not in seen:
        if current == ancestor:
            return True
        seen.add(current)
        folder = await db.get(Folder, current)
        current = folder.parent_id if folder else None
    return False


@router.get("", response_model=list[FolderOut])
async def list_folders(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    rows = (await db.scalars(select(Folder).where(Folder.user_id == user.id))).all()
    paths = build_folder_paths(list(rows))
    return [
        FolderOut(
            id=f.id, name=f.name, parent_id=f.parent_id,
            workspace_id=f.workspace_id, path=paths[f.id], created_at=f.created_at,
        )
        for f in sorted(rows, key=lambda f: paths[f.id].lower())
    ]


@router.post("", response_model=FolderOut, status_code=201)
async def create_folder(
    body: FolderCreateIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await get_owned_workspace(body.workspace_id, db, user)
    if body.parent_id is not None:
        await get_owned_folder(body.parent_id, db, user)
    folder = Folder(
        user_id=user.id, workspace_id=body.workspace_id,
        parent_id=body.parent_id, name=body.name,
    )
    db.add(folder)
    await db.commit()
    paths = await user_folder_paths(db, user.id)
    return FolderOut(
        id=folder.id, name=folder.name, parent_id=folder.parent_id,
        workspace_id=folder.workspace_id, path=paths[folder.id], created_at=folder.created_at,
    )


@router.patch("/{folder_id}", response_model=FolderOut)
async def update_folder(
    folder_id: uuid.UUID,
    body: FolderUpdateIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    folder = await get_owned_folder(folder_id, db, user)
    if body.name is not None:
        folder.name = body.name
    if body.parent_id is not None or body.move_to_root:
        new_parent = None if body.move_to_root else body.parent_id
        if new_parent is not None:
            await get_owned_folder(new_parent, db, user)
            if await _is_descendant(db, user, new_parent, folder.id):
                raise HTTPException(400, "Cannot move a folder inside itself")
        folder.parent_id = new_parent
    await db.commit()
    paths = await user_folder_paths(db, user.id)
    return FolderOut(
        id=folder.id, name=folder.name, parent_id=folder.parent_id,
        workspace_id=folder.workspace_id, path=paths[folder.id], created_at=folder.created_at,
    )


@router.delete("/{folder_id}", status_code=204)
async def delete_folder(
    folder_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a folder; its documents and subfolders move up to the parent."""
    folder = await get_owned_folder(folder_id, db, user)
    await db.execute(
        update(Document)
        .where(Document.folder_id == folder.id, Document.user_id == user.id)
        .values(folder_id=folder.parent_id)
    )
    await db.execute(
        update(Folder)
        .where(Folder.parent_id == folder.id, Folder.user_id == user.id)
        .values(parent_id=folder.parent_id)
    )
    await db.delete(folder)
    await db.commit()
