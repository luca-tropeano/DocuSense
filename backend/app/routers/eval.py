import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models import RagEvaluation, User
from app.schemas import EvalEventOut, EvalMetricsOut
from app.services.eval import get_metrics

router = APIRouter(prefix="/eval", tags=["qualità RAG"])


@router.get("/metrics", response_model=EvalMetricsOut)
async def metrics(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EvalMetricsOut:
    """Metriche aggregate; gli utenti normali vedono solo le proprie risposte."""
    user_id = None if current_user.role == "admin" else current_user.id
    return await get_metrics(db, user_id)


@router.get("/events", response_model=list[EvalEventOut])
async def events(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[RagEvaluation]:
    stmt = select(RagEvaluation).order_by(RagEvaluation.created_at.desc()).limit(limit)
    if current_user.role != "admin":
        stmt = stmt.where(RagEvaluation.user_id == current_user.id)
    return list((await db.scalars(stmt)).all())


@router.delete("/events/{event_id}")
async def delete_event(
    event_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    entry = await db.get(RagEvaluation, event_id)
    if entry is None:
        return {"message": "Valutazione non trovata"}
    if current_user.role != "admin" and entry.user_id != current_user.id:
        return {"message": "Valutazione non trovata"}
    await db.delete(entry)
    await db.commit()
    return {"message": "Valutazione eliminata"}
