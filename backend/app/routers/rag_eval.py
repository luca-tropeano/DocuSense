"""Dataset, benchmark e regression testing della pipeline RAG."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models import EvalCase, EvalRun, User
from app.schemas import (
    EvalCaseIn,
    EvalCaseOut,
    EvalCompareOut,
    EvalGenerateIn,
    EvalRunIn,
    EvalRunOut,
    JobOut,
    MessageAck,
)
from app.services.access import get_accessible_document
from app.services.audit import record_audit
from app.services.jobs import enqueue_job
from app.services.privacy import SanitizationError, sanitize_or_raise
from app.services.rag_eval import (
    METRIC_LABELS,
    build_config,
    compare_runs,
    create_case,
    to_out,
)

router = APIRouter(prefix="/eval", tags=["regression RAG"])


async def _owned_case(db: AsyncSession, case_id: uuid.UUID, user: User) -> EvalCase:
    case = await db.get(EvalCase, case_id)
    if case is None or (case.owner_id != user.id and user.role != "admin"):
        raise HTTPException(status_code=404, detail="Caso di test non trovato")
    return case


async def _owned_run(db: AsyncSession, run_id: uuid.UUID, user: User) -> EvalRun:
    run = await db.get(EvalRun, run_id)
    if run is None or (run.owner_id != user.id and user.role != "admin"):
        raise HTTPException(status_code=404, detail="Benchmark non trovato")
    return run


@router.get("/cases", response_model=list[EvalCaseOut])
async def list_cases(
    group_name: str | None = None,
    limit: int = Query(default=200, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[EvalCase]:
    stmt = select(EvalCase)
    if current_user.role != "admin":
        stmt = stmt.where(EvalCase.owner_id == current_user.id)
    if group_name:
        stmt = stmt.where(EvalCase.group_name == group_name)
    rows = (
        await db.scalars(stmt.order_by(EvalCase.created_at.desc()).limit(limit))
    ).all()
    return list(rows)


@router.post("/cases", response_model=EvalCaseOut, status_code=status.HTTP_201_CREATED)
async def add_case(
    payload: EvalCaseIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EvalCase:
    try:
        return await create_case(db, current_user, payload)
    except SanitizationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.delete("/cases/{case_id}", response_model=MessageAck)
async def delete_case(
    case_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageAck:
    case = await _owned_case(db, case_id, current_user)
    await db.delete(case)
    await db.commit()
    return MessageAck(message="Caso di test eliminato")


@router.post("/cases/generate", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED)
async def generate_dataset(
    payload: EvalGenerateIn,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    document = await get_accessible_document(db, payload.document_id, current_user)
    try:
        group_name = sanitize_or_raise(payload.group_name.strip())
    except SanitizationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    job = await enqueue_job(
        db,
        "eval_generate",
        user_id=current_user.id,
        payload={
            "document_id": str(document.id),
            "count": payload.count,
            "group_name": group_name,
        },
    )
    record_audit(
        db,
        current_user,
        "eval.dataset_generate",
        target_type="document",
        target_id=document.id,
        detail={"count": payload.count, "group": group_name},
        request=request,
    )
    await db.commit()
    await db.refresh(job)
    return job


@router.post("/runs", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED)
async def start_run(
    payload: EvalRunIn,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        label = sanitize_or_raise(payload.label.strip())
        config = build_config(payload)
    except SanitizationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    run = EvalRun(
        owner_id=current_user.id,
        label=label,
        status="queued",
        config=config,
    )
    db.add(run)
    await db.flush()
    job = await enqueue_job(
        db,
        "eval_run",
        user_id=current_user.id,
        payload={"run_id": str(run.id)},
    )
    record_audit(
        db,
        current_user,
        "eval.run_start",
        target_type="eval_run",
        target_id=run.id,
        detail={"label": run.label, "mode": config["mode"]},
        request=request,
    )
    await db.commit()
    await db.refresh(job)
    return job


@router.get("/runs/compare", response_model=EvalCompareOut)
async def compare(
    baseline: uuid.UUID = Query(...),
    candidate: uuid.UUID = Query(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EvalCompareOut:
    first = await _owned_run(db, baseline, current_user)
    second = await _owned_run(db, candidate, current_user)
    return EvalCompareOut(
        baseline=to_out(first),
        candidate=to_out(second),
        deltas=compare_runs(first, second),
        metric_labels=METRIC_LABELS,
    )


@router.get("/runs", response_model=list[EvalRunOut])
async def list_runs(
    limit: int = Query(default=30, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[EvalRunOut]:
    stmt = select(EvalRun)
    if current_user.role != "admin":
        stmt = stmt.where(EvalRun.owner_id == current_user.id)
    rows = (
        await db.scalars(stmt.order_by(EvalRun.created_at.desc()).limit(limit))
    ).all()
    return [to_out(row) for row in rows]


@router.get("/runs/{run_id}", response_model=EvalRunOut)
async def get_run(
    run_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EvalRunOut:
    return to_out(await _owned_run(db, run_id, current_user))
