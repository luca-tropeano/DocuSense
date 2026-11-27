import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models import AuditLog, User
from app.schemas import AuditEventOut
from app.services.access import get_accessible_document

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("/events", response_model=list[AuditEventOut])
async def list_events(
    action: str | None = Query(default=None, max_length=80),
    target_type: str | None = Query(default=None, max_length=40),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[AuditLog]:
    """Gli admin vedono tutte le azioni, gli altri utenti solo le proprie."""
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)
    if current_user.role != "admin":
        stmt = stmt.where(AuditLog.user_id == current_user.id)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if target_type:
        stmt = stmt.where(AuditLog.target_type == target_type)
    return list((await db.scalars(stmt)).all())


@router.get("/document/{document_id}", response_model=list[AuditEventOut])
async def document_events(
    document_id: uuid.UUID,
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[AuditLog]:
    document = await get_accessible_document(db, document_id, current_user)
    rows = (
        await db.scalars(
            select(AuditLog)
            .where(AuditLog.target_id == document.id)
            .order_by(AuditLog.created_at.desc())
            .limit(limit)
        )
    ).all()
    return list(rows)
