"""Utility condivise dai router dei documenti."""

import uuid
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Chunk, Document, Project, SecurityFinding
from app.schemas import DocumentOut
from app.services.secure_storage import StorageEncryptionError, read_decrypted

MEDIA_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "txt": "text/plain; charset=utf-8",
}


def read_file_or_503(path: Path) -> bytes:
    try:
        return read_decrypted(path)
    except StorageEncryptionError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None


def download_name(document: Document, converted_pdf: bool = False) -> str:
    name = document.filename.replace("\\", "/").rsplit("/", 1)[-1]
    if converted_pdf:
        name = f"{Path(name).stem}.pdf" if name else "documento.pdf"
    return name


async def document_out(
    db: AsyncSession, document: Document, job_id: uuid.UUID | None = None
) -> DocumentOut:
    chunk_count = await db.scalar(
        select(func.count()).select_from(Chunk).where(Chunk.document_id == document.id)
    )
    finding_count = await db.scalar(
        select(func.count())
        .select_from(SecurityFinding)
        .where(SecurityFinding.document_id == document.id)
    )
    project_name = None
    if document.project_id:
        project_name = await db.scalar(
            select(Project.name).where(Project.id == document.project_id)
        )
    return DocumentOut.model_validate(document).model_copy(
        update={
            "chunk_count": chunk_count or 0,
            "finding_count": finding_count or 0,
            "project_name": project_name,
            "summary": document.summary,
            "summary_focus": document.summary_focus,
            "tags": document.tags or [],
            "job_id": job_id,
        }
    )
