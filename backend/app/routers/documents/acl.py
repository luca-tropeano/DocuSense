"""ACL esplicite per singolo documento."""

import uuid

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models import DocumentAcl, User
from app.routers.documents.router import router
from app.schemas import AclEntryIn, AclEntryOut, MessageAck
from app.services.access import can_manage_document, get_accessible_document
from app.services.accounts import account_email
from app.services.audit import record_audit


def _acl_out(entry: DocumentAcl, email: str, full_name: str | None) -> AclEntryOut:
    return AclEntryOut(
        id=entry.id,
        document_id=entry.document_id,
        user_id=entry.user_id,
        email=email,
        full_name=full_name,
        permission=entry.permission,
        created_at=entry.created_at,
    )


async def _require_manage(db: AsyncSession, document, current_user: User) -> None:
    if not await can_manage_document(db, document, current_user):
        raise HTTPException(status_code=403, detail="Permesso negato su questo documento")


@router.get("/{document_id}/acl", response_model=list[AclEntryOut])
async def list_acl(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[AclEntryOut]:
    document = await get_accessible_document(db, document_id, current_user)
    rows = (
        await db.execute(
            select(DocumentAcl, User.email, User.full_name)
            .join(User, DocumentAcl.user_id == User.id)
            .where(DocumentAcl.document_id == document.id)
            .order_by(DocumentAcl.created_at.asc())
        )
    ).all()
    return [_acl_out(entry, email, full_name) for entry, email, full_name in rows]


@router.post(
    "/{document_id}/acl", response_model=AclEntryOut, status_code=status.HTTP_201_CREATED
)
async def grant_acl(
    document_id: uuid.UUID,
    payload: AclEntryIn,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AclEntryOut:
    document = await get_accessible_document(db, document_id, current_user)
    await _require_manage(db, document, current_user)

    email = account_email(payload.email)
    target = await db.scalar(select(User).where(User.email == email))
    if target is None:
        raise HTTPException(status_code=404, detail="Utente non trovato")
    if target.id == document.owner_id:
        raise HTTPException(status_code=400, detail="Il proprietario ha già accesso completo")

    entry = await db.scalar(
        select(DocumentAcl).where(
            DocumentAcl.document_id == document.id,
            DocumentAcl.user_id == target.id,
            DocumentAcl.permission == payload.permission,
        )
    )
    if entry is None:
        entry = DocumentAcl(
            document_id=document.id,
            user_id=target.id,
            permission=payload.permission,
        )
        db.add(entry)
    await db.flush()
    await db.refresh(entry)

    record_audit(
        db,
        current_user,
        "document.acl.grant",
        target_type="document",
        target_id=document.id,
        detail={"email": email, "permission": payload.permission},
        request=request,
    )
    await db.commit()
    return _acl_out(entry, target.email, target.full_name)


@router.delete("/{document_id}/acl/{user_id}", response_model=MessageAck)
async def revoke_acl(
    document_id: uuid.UUID,
    user_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageAck:
    document = await get_accessible_document(db, document_id, current_user)
    await _require_manage(db, document, current_user)

    entries = (
        await db.scalars(
            select(DocumentAcl).where(
                DocumentAcl.document_id == document.id,
                DocumentAcl.user_id == user_id,
            )
        )
    ).all()
    if not entries:
        raise HTTPException(status_code=404, detail="Permesso non trovato")
    for entry in entries:
        await db.delete(entry)

    record_audit(
        db,
        current_user,
        "document.acl.revoke",
        target_type="document",
        target_id=document.id,
        detail={"user_id": str(user_id)},
        request=request,
    )
    await db.commit()
    return MessageAck(message="Permesso rimosso")
