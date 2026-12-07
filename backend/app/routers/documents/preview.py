"""Anteprima, download e rendering dei documenti."""

import asyncio
import subprocess
import uuid
from pathlib import Path
from urllib.parse import quote

from fastapi import Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.deps import get_current_user, get_current_user_from_query
from app.models import Chunk, User
from app.routers.documents.common import (
    MEDIA_TYPES,
    download_name,
    read_file_or_503,
)
from app.routers.documents.router import router
from app.schemas import DocumentPreviewOut, PreviewChunkOut
from app.services.access import get_accessible_document
from app.services.audit import record_audit
from app.services.preview import render_page, render_to_pdf
from app.services.secure_storage import StorageEncryptionError

PREVIEW_ERRORS = (
    RuntimeError,
    FileNotFoundError,
    StorageEncryptionError,
    subprocess.TimeoutExpired,
)


def _require_preview_enabled() -> None:
    if not settings.preview_enabled:
        raise HTTPException(status_code=403, detail="Anteprima disabilitata")


async def _rendered_source(document) -> bytes:
    """Restituisce il contenuto da mostrare: originale o conversione PDF."""
    source = Path(document.stored_path)
    if not source.is_file():
        raise HTTPException(status_code=404, detail="File non disponibile")
    if document.file_type in {"docx", "xlsx"}:
        try:
            return await render_to_pdf(source, document.id)
        except PREVIEW_ERRORS as exc:
            raise HTTPException(
                status_code=503,
                detail="Anteprima non disponibile per questo formato.",
            ) from exc
    return read_file_or_503(source)


@router.get("/{document_id}/file")
async def get_document_file(
    document_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Restituisce il file originale per l'anteprima delle citazioni."""
    _require_preview_enabled()
    document = await get_accessible_document(db, document_id, current_user)
    record_audit(
        db,
        current_user,
        "document.download",
        target_type="document",
        target_id=document.id,
        detail={"filename": document.filename},
        request=request,
    )
    await db.commit()
    path = Path(document.stored_path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="File non disponibile")
    return Response(
        content=read_file_or_503(path),
        media_type=MEDIA_TYPES.get(document.file_type, "application/octet-stream"),
        headers={
            "Content-Disposition": (
                f"attachment; filename*=UTF-8''{quote(download_name(document), safe='')}"
            )
        },
    )


@router.get("/{document_id}/render")
async def document_render(
    document_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user_from_query),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Restituisce il documento da mostrare: PDF/TXT originali, DOCX/XLSX in PDF."""
    _require_preview_enabled()
    document = await get_accessible_document(db, document_id, current_user)
    content = await _rendered_source(document)
    header_format = "pdf"
    if document.file_type == "txt":
        header_format = "text"

    record_audit(
        db,
        current_user,
        "document.render",
        target_type="document",
        target_id=document.id,
        detail={"format": header_format},
        request=request,
    )
    await db.commit()
    media_type = (
        "text/plain; charset=utf-8"
        if header_format == "text"
        else "application/pdf"
    )
    preview_name = download_name(document, document.file_type in {"docx", "xlsx"})
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "X-Preview-Format": header_format,
            "Content-Disposition": (
                f"inline; filename*=UTF-8''{quote(preview_name, safe='')}"
            ),
        },
    )


@router.get("/{document_id}/pages/{page_number}")
async def document_page(
    document_id: uuid.UUID,
    page_number: int,
    request: Request,
    current_user: User = Depends(get_current_user_from_query),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Pagina del documento come immagine PNG per l'anteprima visiva."""
    _require_preview_enabled()
    document = await get_accessible_document(db, document_id, current_user)
    if document.file_type == "txt":
        raise HTTPException(status_code=404, detail="Il testo non ha pagine renderizzate")
    data = await _rendered_source(document)

    try:
        image = await asyncio.to_thread(render_page, data, page_number)
    except (IndexError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail="Pagina non disponibile") from exc

    record_audit(
        db,
        current_user,
        "document.render_page",
        target_type="document",
        target_id=document.id,
        detail={"page": page_number},
        request=request,
    )
    await db.commit()
    return Response(
        content=image,
        media_type="image/png",
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.get("/{document_id}/preview", response_model=DocumentPreviewOut)
async def document_preview(
    document_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentPreviewOut:
    """Anteprima testuale del documento, usata dal pannello chat contestuale."""
    document = await get_accessible_document(db, document_id, current_user)
    rows = (
        await db.scalars(
            select(Chunk)
            .where(Chunk.document_id == document.id)
            .order_by(Chunk.chunk_index.asc())
            .limit(40)
        )
    ).all()
    record_audit(
        db,
        current_user,
        "document.preview",
        target_type="document",
        target_id=document.id,
        request=request,
    )
    await db.commit()
    return DocumentPreviewOut(
        document_id=document.id,
        filename=document.filename,
        file_type=document.file_type,
        page_count=document.page_count,
        summary=document.summary,
        summary_focus=document.summary_focus,
        tags=document.tags or [],
        chunks=[
            PreviewChunkOut(
                content=chunk.content,
                location=chunk.location,
                page_number=chunk.page_number,
                sheet_name=chunk.sheet_name,
                paragraph_index=chunk.paragraph_index,
                row_number=chunk.row_number,
            )
            for chunk in rows
        ],
    )
