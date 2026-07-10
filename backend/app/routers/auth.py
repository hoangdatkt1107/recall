from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..deps import auth_rate_limit, get_current_user
from ..models import Session, User, Workspace
from ..schemas import (
    AccountDeleteIn,
    LoginIn,
    PasswordChangeIn,
    ProfileUpdateIn,
    RefreshIn,
    RegisterIn,
    TokenPair,
    UserOut,
)
from ..security import (
    create_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    refresh_expiry,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])


async def _issue_tokens(db: AsyncSession, user: User) -> TokenPair:
    refresh = new_refresh_token()
    db.add(
        Session(
            user_id=user.id,
            refresh_token_hash=hash_refresh_token(refresh),
            expires_at=refresh_expiry(),
        )
    )
    await db.commit()
    return TokenPair(access_token=create_access_token(user.id), refresh_token=refresh)


@router.post("/register", response_model=TokenPair, dependencies=[Depends(auth_rate_limit)])
async def register(body: RegisterIn, db: AsyncSession = Depends(get_db)):
    existing = await db.scalar(select(User).where(User.email == body.email.lower()))
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email is already registered")
    user = User(
        email=body.email.lower(),
        password_hash=hash_password(body.password),
        display_name=body.display_name or body.email.split("@")[0],
    )
    db.add(user)
    await db.flush()
    db.add(Workspace(user_id=user.id, name="My Workspace"))
    return await _issue_tokens(db, user)


@router.post("/login", response_model=TokenPair, dependencies=[Depends(auth_rate_limit)])
async def login(body: LoginIn, db: AsyncSession = Depends(get_db)):
    user = await db.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    return await _issue_tokens(db, user)


@router.post("/refresh", response_model=TokenPair, dependencies=[Depends(auth_rate_limit)])
async def refresh(body: RefreshIn, db: AsyncSession = Depends(get_db)):
    from datetime import UTC, datetime

    token_hash = hash_refresh_token(body.refresh_token)
    session = await db.scalar(select(Session).where(Session.refresh_token_hash == token_hash))
    if session is None or session.expires_at < datetime.now(UTC):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired refresh token")
    user = await db.get(User, session.user_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User no longer exists")
    await db.delete(session)
    return await _issue_tokens(db, user)


@router.post("/logout", status_code=204)
async def logout(body: RefreshIn, db: AsyncSession = Depends(get_db)):
    await db.execute(
        delete(Session).where(Session.refresh_token_hash == hash_refresh_token(body.refresh_token))
    )
    await db.commit()


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)):
    return user


@router.patch("/me", response_model=UserOut)
async def update_profile(
    body: ProfileUpdateIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user.display_name = body.display_name
    await db.commit()
    return user


@router.post("/change-password", status_code=204)
async def change_password(
    body: PasswordChangeIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Current password is incorrect")
    user.password_hash = hash_password(body.new_password)
    # Invalidate all sessions so stolen refresh tokens die with the old password
    await db.execute(delete(Session).where(Session.user_id == user.id))
    await db.commit()


@router.post("/delete-account", status_code=204)
async def delete_account(
    body: AccountDeleteIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Password is incorrect")
    await db.delete(user) 
    await db.commit()
