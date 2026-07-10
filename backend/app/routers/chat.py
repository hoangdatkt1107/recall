import json
import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import SessionLocal, get_db
from ..deps import chat_rate_limit, get_current_user
from ..models import ChatMessage, ChatSession, Document, User, UserSettings
from ..schemas import ChatAskIn, ChatMessageOut, ChatSessionOut
from ..services.llm import get_llm_provider
from ..services.rag import build_messages, retrieve
from .folders import user_folder_paths

router = APIRouter(prefix="/chat", tags=["chat"])


async def _get_owned_session(
    session_id: uuid.UUID, db: AsyncSession, user: User
) -> ChatSession:
    session = await db.get(ChatSession, session_id)
    if session is None or session.user_id != user.id:
        raise HTTPException(404, "Chat session not found")
    return session


@router.get("/sessions", response_model=list[ChatSessionOut])
async def list_sessions(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    rows = await db.scalars(
        select(ChatSession)
        .where(ChatSession.user_id == user.id)
        .order_by(ChatSession.created_at.desc())
    )
    return list(rows)


@router.post("/sessions", response_model=ChatSessionOut, status_code=201)
async def create_session(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    session = ChatSession(user_id=user.id)
    db.add(session)
    await db.commit()
    return session


@router.delete("/sessions/{session_id}", status_code=204)
async def delete_session(
    session_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session = await _get_owned_session(session_id, db, user)
    await db.delete(session)
    await db.commit()


@router.get("/sessions/{session_id}/messages", response_model=list[ChatMessageOut])
async def list_messages(
    session_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_owned_session(session_id, db, user)
    rows = await db.scalars(
        select(ChatMessage)
        .where(ChatMessage.chat_session_id == session_id)
        .order_by(ChatMessage.created_at)
    )
    return list(rows)


@router.post("/sessions/{session_id}/messages", dependencies=[Depends(chat_rate_limit)])
async def ask(
    session_id: uuid.UUID,
    body: ChatAskIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """RAG Q&A over the user's documents, streamed as Server-Sent Events.

    Event order: `citations` (JSON list) -> many `token` events -> `done`.
    """
    session = await _get_owned_session(session_id, db, user)

    prior = (
        await db.scalars(
            select(ChatMessage)
            .where(ChatMessage.chat_session_id == session_id)
            .order_by(ChatMessage.created_at)
        )
    ).all()
    history = [{"role": m.role, "content": m.content} for m in prior]

    retrieved = await retrieve(db, user.id, body.message)
    folder_paths = await user_folder_paths(db, user.id)
    docs = (
        await db.execute(
            select(Document.title, Document.folder_id)
            .where(Document.user_id == user.id)
            .order_by(Document.updated_at.desc())
        )
    ).all()
    inventory = [
        (title, folder_paths.get(fid, "") if fid else "") for title, fid in docs
    ]
    messages, citations = build_messages(
        body.message, retrieved, history, folder_paths=folder_paths, inventory=inventory
    )
    user_settings = await db.get(UserSettings, user.id)
    provider = get_llm_provider(user_settings)

    db.add(ChatMessage(chat_session_id=session.id, role="user", content=body.message))
    if session.title == "New chat":
        session.title = body.message[:80]
    await db.commit()

    citations_payload = [c.as_dict() for c in citations]
    session_id_val = session.id

    async def event_stream():
        yield f"event: citations\ndata: {json.dumps(citations_payload)}\n\n"
        answer_parts: list[str] = []
        try:
            async for token in provider.chat_stream(messages):
                answer_parts.append(token)
                yield f"event: token\ndata: {json.dumps(token)}\n\n"
        except Exception as e:
            yield f"event: error\ndata: {json.dumps(str(e))}\n\n"
        answer = "".join(answer_parts)
        if answer:
            # The request-scoped DB session may be closed by now - use a fresh one
            async with SessionLocal() as save_db:
                save_db.add(
                    ChatMessage(
                        chat_session_id=session_id_val,
                        role="assistant",
                        content=answer,
                        citations=citations_payload,
                    )
                )
                await save_db.commit()
        yield "event: done\ndata: {}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
