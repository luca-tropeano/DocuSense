"""Endpoint di osservabilità: contatori e ultimi errori lato server."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_admin_user
from app.models import ErrorEvent
from app.observability import metrics_snapshot
from app.schemas import ErrorEventOut, ObservabilityMetricsOut

router = APIRouter(prefix="/observability", tags=["osservabilità"])


@router.get("/metrics", response_model=ObservabilityMetricsOut)
async def metrics(
    admin: object = Depends(get_admin_user),
) -> ObservabilityMetricsOut:
    snapshot = metrics_snapshot()
    return ObservabilityMetricsOut(
        uptime_seconds=float(snapshot["uptime_seconds"]),
        counters=dict(snapshot["counters"]),
        request_id="-",
    )


@router.get("/errors", response_model=list[ErrorEventOut])
async def errors(
    limit: int = Query(default=50, ge=1, le=200),
    admin: object = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
) -> list[ErrorEvent]:
    rows = (
        await db.scalars(
            select(ErrorEvent).order_by(ErrorEvent.created_at.desc()).limit(limit)
        )
    ).all()
    return list(rows)
