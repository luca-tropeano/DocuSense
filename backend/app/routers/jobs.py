import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models import Job, User
from app.schemas import JobOut, MessageAck
from app.services.access import get_accessible_document
from app.services.audit import record_audit

router = APIRouter(tags=["job"])


async def _owned_job(
    db: AsyncSession, job_id: uuid.UUID, user: User
) -> Job:
    job = await db.get(Job, job_id)
    if job is None or (job.user_id != user.id and user.role != "admin"):
        raise HTTPException(status_code=404, detail="Job non trovato")
    return job


@router.get("/jobs/{job_id}", response_model=JobOut)
async def get_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Job:
    return await _owned_job(db, job_id, current_user)


@router.get("/documents/{document_id}/jobs", response_model=list[JobOut])
async def list_document_jobs(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[Job]:
    document = await get_accessible_document(db, document_id, current_user)
    rows = (
        await db.scalars(
            select(Job)
            .where(Job.document_id == document.id)
            .order_by(Job.created_at.desc())
            .limit(20)
        )
    ).all()
    return list(rows)


@router.post("/jobs/{job_id}/cancel", response_model=JobOut)
async def cancel_job(
    job_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Job:
    job = await _owned_job(db, job_id, current_user)
    if job.status not in {"queued", "running"}:
        raise HTTPException(status_code=409, detail="Il job non è più attivo")
    job.cancel_requested = True
    job.message = "Annullamento richiesto"
    record_audit(
        db,
        current_user,
        "job.cancel",
        target_type="job",
        target_id=job.id,
        detail={"kind": job.kind},
        request=request,
    )
    await db.commit()
    await db.refresh(job)
    return job


@router.post("/jobs/{job_id}/retry", response_model=JobOut)
async def retry_job(
    job_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Job:
    job = await _owned_job(db, job_id, current_user)
    if job.status != "failed":
        raise HTTPException(status_code=409, detail="Solo i job falliti possono essere ripetuti")
    job.status = "queued"
    job.progress = 0
    job.message = "In coda dopo ripetizione"
    job.attempts = 0
    job.error = None
    job.started_at = None
    job.finished_at = None
    job.created_at = datetime.now(timezone.utc)
    record_audit(
        db,
        current_user,
        "job.retry",
        target_type="job",
        target_id=job.id,
        detail={"document_id": str(job.document_id) if job.document_id else None},
        request=request,
    )
    await db.commit()
    await db.refresh(job)
    return job
