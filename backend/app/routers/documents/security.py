"""Revisione di sicurezza e rigenerazione dei riassunti mirati."""

import uuid

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models import Document, SecurityFinding, User
from app.routers.documents.router import router
from app.schemas import MessageAck, SecurityFindingOut, SummaryIn
from app.services.access import get_accessible_document, require_document_write
from app.services.audit import record_audit
from app.services.jobs import enqueue_job
from app.services.privacy import sanitize_or_raise


@router.get("/{document_id}/security", response_model=list[SecurityFindingOut])
async def document_security(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SecurityFindingOut]:
    document = await get_accessible_document(db, document_id, current_user)
    rows = (
        await db.execute(
            select(SecurityFinding, Document.filename)
            .join(Document, SecurityFinding.document_id == Document.id)
            .where(SecurityFinding.document_id == document.id)
            .order_by(SecurityFinding.created_at.desc())
        )
    ).all()
    return [
        SecurityFindingOut.model_validate(finding).model_copy(
            update={"document_filename": filename}
        )
        for finding, filename in rows
    ]


@router.post("/{document_id}/security/acknowledge", response_model=MessageAck)
async def acknowledge_security(
    document_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageAck:
    document = await get_accessible_document(db, document_id, current_user)
    await require_document_write(db, document, current_user)
    document.security_reviewed = True
    record_audit(
        db,
        current_user,
        "document.security.acknowledge",
        target_type="document",
        target_id=document.id,
        request=request,
    )
    await enqueue_job(
        db,
        "process",
        document_id=document.id,
        user_id=current_user.id,
        payload={"skip_security": True, "focus": document.summary_focus},
    )
    await db.commit()
    return MessageAck(message="Revisione confermata: indicizzazione in coda")


@router.post("/{document_id}/summary/regenerate", response_model=MessageAck)
async def regenerate_summary(
    document_id: uuid.UUID,
    payload: SummaryIn,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageAck:
    document = await get_accessible_document(db, document_id, current_user)
    await require_document_write(db, document, current_user)
    if document.status != "ready":
        raise HTTPException(status_code=409, detail="Il documento non è ancora pronto")
    focus = sanitize_or_raise(" ".join(payload.focus.split())[:500])
    await enqueue_job(
        db,
        "summary",
        document_id=document.id,
        user_id=current_user.id,
        payload={"focus": focus},
    )
    record_audit(
        db,
        current_user,
        "document.summary.regenerate",
        target_type="document",
        target_id=document.id,
        detail={"focus": focus},
        request=request,
    )
    await db.commit()
    return MessageAck(message="Riassunto mirato rigenerato in coda")
