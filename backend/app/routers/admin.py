import uuid
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_admin_user
from app.models import Chunk, Document, User, UserIdentity
from app.schemas import (
    AdminStatsOut,
    AdminUserCreate,
    AdminUserOut,
    AdminUserUpdate,
    MessageAck,
)
from app.security import hash_password
from app.services.accounts import account_email, account_full_name
from app.services.audit import record_audit
from app.services.users import user_payload

router = APIRouter(prefix="/admin", tags=["amministrazione"])


def _out(user: User, identities: list[dict] | None = None) -> AdminUserOut:
    items = identities or []
    payload = user_payload(user, [item["provider"] for item in items])
    payload["identities"] = items
    return AdminUserOut.model_validate(payload)


async def _identities_by_user(db: AsyncSession) -> dict[uuid.UUID, list[dict]]:
    rows = (
        await db.scalars(select(UserIdentity).order_by(UserIdentity.created_at))
    ).all()
    grouped: dict[uuid.UUID, list[dict]] = defaultdict(list)
    for item in rows:
        grouped[item.user_id].append(
            {
                "id": item.id,
                "provider": item.provider,
                "email": item.email,
                "created_at": item.created_at,
            }
        )
    return grouped


@router.get("/users", response_model=list[AdminUserOut])
async def list_users(
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
) -> list[AdminUserOut]:
    users = (await db.scalars(select(User).order_by(User.created_at.desc()))).all()
    grouped = await _identities_by_user(db)
    return [_out(user, grouped.get(user.id)) for user in users]


@router.post("/users", response_model=AdminUserOut, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: AdminUserCreate,
    request: Request,
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
) -> AdminUserOut:
    email = account_email(payload.email)
    if await db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=400, detail="Questa email è già registrata")
    user = User(
        email=email,
        hashed_password=hash_password(payload.password),
        full_name=account_full_name(payload.full_name),
        role=payload.role,
        is_active=True,
        auth_provider="local",
    )
    db.add(user)
    await db.flush()
    record_audit(
        db,
        admin,
        "admin.user.create",
        target_type="user",
        target_id=user.id,
        detail={"email": email, "role": user.role},
        request=request,
    )
    await db.commit()
    await db.refresh(user)
    return _out(user)


@router.patch("/users/{user_id}", response_model=AdminUserOut)
async def update_user(
    user_id: uuid.UUID,
    payload: AdminUserUpdate,
    request: Request,
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
) -> AdminUserOut:
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Utente non trovato")
    if user.id == admin.id and (payload.role == "user" or payload.is_active is False):
        raise HTTPException(
            status_code=400, detail="Non puoi modificare il tuo stesso account amministratore"
        )

    if payload.role is not None:
        user.role = payload.role
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.full_name is not None:
        user.full_name = account_full_name(payload.full_name) or None

    record_audit(
        db,
        admin,
        "admin.user.update",
        target_type="user",
        target_id=user.id,
        detail=payload.model_dump(exclude_none=True),
        request=request,
    )
    await db.commit()
    await db.refresh(user)
    grouped = await _identities_by_user(db)
    return _out(user, grouped.get(user.id))


@router.delete("/users/{user_id}", response_model=MessageAck)
async def delete_user(
    user_id: uuid.UUID,
    request: Request,
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
) -> MessageAck:
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Utente non trovato")
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="Non puoi eliminare il tuo account")

    record_audit(
        db,
        admin,
        "admin.user.delete",
        target_type="user",
        target_id=user.id,
        detail={"email": user.email},
        request=request,
    )
    await db.delete(user)
    await db.commit()
    return MessageAck(message="Utente eliminato")


@router.get("/stats", response_model=AdminStatsOut)
async def stats(
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
) -> AdminStatsOut:
    users = await db.scalar(select(func.count()).select_from(User)) or 0
    documents = await db.scalar(select(func.count()).select_from(Document)) or 0
    chunks = await db.scalar(select(func.count()).select_from(Chunk)) or 0

    status_rows = (
        await db.execute(
            select(Document.status, func.count()).group_by(Document.status)
        )
    ).all()
    type_rows = (
        await db.execute(
            select(Document.file_type, func.count()).group_by(Document.file_type)
        )
    ).all()

    return AdminStatsOut(
        users=users,
        documents=documents,
        chunks=chunks,
        by_status={str(key): value for key, value in status_rows},
        by_type={str(key): value for key, value in type_rows},
    )
