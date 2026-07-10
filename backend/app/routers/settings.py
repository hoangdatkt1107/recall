from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..db import get_db
from ..deps import get_current_user
from ..models import User, UserSettings
from ..schemas import SettingsOut, SettingsUpdateIn
from ..services.crypto import encrypt_secret

router = APIRouter(prefix="/settings", tags=["settings"])
app_settings = get_settings()


async def _get_or_create(db: AsyncSession, user: User) -> UserSettings:
    row = await db.get(UserSettings, user.id)
    if row is None:
        row = UserSettings(user_id=user.id)
        db.add(row)
        await db.flush()
    return row


def _to_out(row: UserSettings) -> SettingsOut:
    return SettingsOut(
        llm_provider=row.llm_provider or app_settings.llm_provider,
        ollama_model=row.ollama_model or app_settings.ollama_model,
        gemini_model=row.gemini_model or app_settings.gemini_model,
        has_gemini_key=bool(row.gemini_key_enc),
    )


@router.get("", response_model=SettingsOut)
async def get_user_settings(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    row = await _get_or_create(db, user)
    await db.commit()
    return _to_out(row)


@router.put("", response_model=SettingsOut)
async def update_user_settings(
    body: SettingsUpdateIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    row = await _get_or_create(db, user)
    if body.llm_provider is not None:
        row.llm_provider = body.llm_provider
    if body.gemini_key is not None:
        # Empty string clears the stored key; never return or log the plaintext
        row.gemini_key_enc = encrypt_secret(body.gemini_key) if body.gemini_key else None
    if body.gemini_model is not None:
        row.gemini_model = body.gemini_model or None
    if body.ollama_model is not None:
        row.ollama_model = body.ollama_model or None
    await db.commit()
    return _to_out(row)
