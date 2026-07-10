import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..deps import get_current_user
from ..models import User, Workspace
from ..schemas import WorkspaceIn, WorkspaceOut

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


async def get_owned_workspace(
    workspace_id: uuid.UUID, db: AsyncSession, user: User
) -> Workspace:
    ws = await db.get(Workspace, workspace_id)
    if ws is None or ws.user_id != user.id:
        raise HTTPException(404, "Workspace not found")
    return ws


@router.get("", response_model=list[WorkspaceOut])
async def list_workspaces(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    rows = await db.scalars(
        select(Workspace).where(Workspace.user_id == user.id).order_by(Workspace.created_at)
    )
    return list(rows)


@router.post("", response_model=WorkspaceOut, status_code=201)
async def create_workspace(
    body: WorkspaceIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    ws = Workspace(user_id=user.id, name=body.name)
    db.add(ws)
    await db.commit()
    return ws


@router.patch("/{workspace_id}", response_model=WorkspaceOut)
async def rename_workspace(
    workspace_id: uuid.UUID,
    body: WorkspaceIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ws = await get_owned_workspace(workspace_id, db, user)
    ws.name = body.name
    await db.commit()
    return ws


@router.delete("/{workspace_id}", status_code=204)
async def delete_workspace(
    workspace_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ws = await get_owned_workspace(workspace_id, db, user)
    count = len((await db.scalars(select(Workspace).where(Workspace.user_id == user.id))).all())
    if count <= 1:
        raise HTTPException(400, "Cannot delete your only workspace")
    await db.delete(ws)
    await db.commit()
