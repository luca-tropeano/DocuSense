"""Caricamento e registrazione di nuove versioni di documento."""

import uuid
from pathlib import Path

from fastapi import Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.deps import get_current_user
from app.models import Document, User
from app.routers.documents.common import document_out
from app.routers.documents.router import router
from app.schemas import DocumentOut
from app.services.access import get_accessible_project
from app.services.audit import record_audit
from app.services.ingestion import SUPPORTED_EXTENSIONS
from app.services.jobs import enqueue_job
from app.services.privacy import (
    SanitizationError,
    sanitize_filename,
    sanitize_or_raise,
    staging_path,
)
from app.services.secure_storage import (
    StorageEncryptionError,
    validate_storage_key,
    write_encrypted,
)


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    project_id: uuid.UUID | None = Form(None),
    focus: str | None = Form(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentOut:
    original_name = file.filename or "documento"
    extension = original_name.rsplit(".", 1)[-1].lower() if "." in original_name else ""
    if extension not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Formato non supportato. Carica un file PDF, DOCX, XLSX o TXT.",
        )

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Il file è vuoto")
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(
            status_code=413,
            detail=f"Il file supera il limite di {settings.max_upload_mb} MB",
        )

    if project_id is not None:
        await get_accessible_project(db, project_id, current_user)

    # In non anon l'originale può essere salvato solo cifrato: senza chiave
    # valida il caricamento viene bloccato invece di scrivere chiari su disco.
    if not settings.privacy_anon:
        try:
            validate_storage_key()
        except StorageEncryptionError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from None

    # In anon il nome file e il focus sono sanificati PRIMA di qualsiasi
    # scrittura su DB, audit o job. Se non è possibile, si blocca tutto.
    try:
        display_name = (
            sanitize_filename(original_name) if settings.privacy_anon else original_name
        )
        clean_focus = " ".join((focus or "").split())[:500] or None
        clean_focus = sanitize_or_raise(clean_focus) if clean_focus else None
    except SanitizationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None

    scope = select(Document).where(
        Document.filename == display_name, Document.is_current.is_(True)
    )
    if project_id is not None:
        scope = scope.where(Document.project_id == project_id)
    else:
        scope = scope.where(
            Document.project_id.is_(None), Document.owner_id == current_user.id
        )
    previous = (await db.scalars(scope.order_by(Document.version.desc()).limit(1))).first()

    document = Document(
        owner_id=current_user.id,
        project_id=project_id,
        parent_document_id=previous.id if previous else None,
        filename=display_name,
        file_type=extension,
        size_bytes=len(content),
        status="pending",
        stored_path="",
        version=(previous.version + 1) if previous else 1,
        is_current=True,
        summary_focus=clean_focus,
    )
    if previous is not None:
        previous.is_current = False

    db.add(document)
    await db.flush()

    # In anon il grezzo resta solo in una cartella di staging e il job lo
    # elimina sempre; la copia persistente conterrà soltanto testo sanificato.
    destination = (
        staging_path(document.id, extension)
        if settings.privacy_anon
        else Path(settings.upload_dir) / f"{document.id}.{extension}"
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        if settings.privacy_anon:
            destination.write_bytes(content)
        else:
            write_encrypted(destination, content)
    except StorageEncryptionError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    document.stored_path = str(destination)

    record_audit(
        db,
        current_user,
        "document.upload",
        target_type="document",
        target_id=document.id,
        detail={
            "filename": display_name,
            "version": document.version,
            "focus": document.summary_focus,
        },
        request=request,
    )
    job = await enqueue_job(
        db,
        "process",
        document_id=document.id,
        user_id=current_user.id,
        payload={"focus": clean_focus, "skip_security": False},
    )
    await db.commit()
    await db.refresh(document)
    return await document_out(db, document, job_id=job.id)
