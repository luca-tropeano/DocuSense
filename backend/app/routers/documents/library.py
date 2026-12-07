"""Elenco, dettaglio, rinomina ed eliminazione dei documenti."""

import shutil
import uuid
from pathlib import Path

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.deps import get_current_user
from app.models import Document, User
from app.routers.documents.common import document_out
from app.routers.documents.router import router
from app.schemas import DocumentOut, MessageAck, RenameIn
from app.services.access import (
    document_access_clause,
    get_accessible_document,
    require_document_write,
)
from app.services.audit import record_audit
from app.services.privacy import SanitizationError, sanitize_filename, sanitize_or_raise


@router.get("", response_model=list[DocumentOut])
async def list_documents(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[DocumentOut]:
    stmt = (
        select(Document)
        .where(
            Document.is_current.is_(True),
            document_access_clause(current_user.id, current_user.role == "admin"),
        )
        .order_by(Document.created_at.desc())
    )
    documents = (await db.scalars(stmt)).all()
    return [await document_out(db, document) for document in documents]


@router.get("/{document_id}", response_model=DocumentOut)
async def get_document(
    document_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentOut:
    document = await get_accessible_document(db, document_id, current_user)
    record_audit(
        db,
        current_user,
        "document.read",
        target_type="document",
        target_id=document.id,
        detail={"filename": document.filename},
        request=request,
    )
    await db.commit()
    return await document_out(db, document)


@router.patch("/{document_id}", response_model=DocumentOut)
async def rename_document(
    document_id: uuid.UUID,
    payload: RenameIn,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentOut:
    document = await get_accessible_document(db, document_id, current_user)
    await require_document_write(db, document, current_user)
    previous_name = document.filename
    try:
        document.filename = (
            sanitize_filename(payload.filename.strip())
            if settings.privacy_anon
            else sanitize_or_raise(payload.filename.strip())
        )
    except SanitizationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    record_audit(
        db,
        current_user,
        "document.rename",
        target_type="document",
        target_id=document.id,
        detail={"from": previous_name, "to": document.filename},
        request=request,
    )
    await db.commit()
    await db.refresh(document)
    return await document_out(db, document)


@router.delete("/{document_id}", response_model=MessageAck)
async def delete_document(
    document_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageAck:
    document = await get_accessible_document(db, document_id, current_user)
    await require_document_write(db, document, current_user)
    record_audit(
        db,
        current_user,
        "document.delete",
        target_type="document",
        target_id=document.id,
        detail={"filename": document.filename},
        request=request,
    )

    if document.parent_document_id is not None:
        parent = await db.get(Document, document.parent_document_id)
        if parent is not None:
            parent.is_current = True

    Path(document.stored_path).unlink(missing_ok=True)
    shutil.rmtree(Path(settings.upload_dir) / "preview" / str(document.id), ignore_errors=True)
    await db.delete(document)
    await db.commit()
    return MessageAck(message="Documento eliminato")
