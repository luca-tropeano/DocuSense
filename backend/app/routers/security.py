from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models import Document, ProjectMember, SecurityFinding, User
from app.schemas import SecurityFindingOut
from app.services.access import document_access_clause

router = APIRouter(prefix="/security", tags=["sicurezza"])


@router.get("/findings", response_model=list[SecurityFindingOut])
async def list_findings(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SecurityFindingOut]:
    rows = (
        await db.execute(
            select(SecurityFinding, Document.filename)
            .join(Document, SecurityFinding.document_id == Document.id)
            .where(document_access_clause(current_user.id, current_user.role == "admin"))
            .order_by(SecurityFinding.created_at.desc())
            .limit(200)
        )
    ).all()
    return [
        SecurityFindingOut.model_validate(finding).model_copy(
            update={"document_filename": filename}
        )
        for finding, filename in rows
    ]
