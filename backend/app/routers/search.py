from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models import Document, Project, User
from app.schemas import SearchFacetsOut, SearchIn, SearchResult
from app.services.access import document_access_clause
from app.services.rag import retrieve

router = APIRouter(prefix="/search", tags=["ricerca"])


@router.post("", response_model=list[SearchResult])
async def semantic_search(
    payload: SearchIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SearchResult]:
    return await retrieve(
        db,
        payload.query,
        current_user.id,
        current_user.role == "admin",
        payload.limit,
        payload.document_id,
        payload.mode,
        rerank=payload.mode == "rerank",
        project_id=payload.project_id,
        file_type=payload.file_type,
        tags=payload.tags,
        date_from=payload.date_from,
        date_to=payload.date_to,
        include_summary=payload.include_summary,
    )


@router.get("/facets", response_model=SearchFacetsOut)
async def search_facets(
    document_id: str | None = Query(default=None),
    project_id: str | None = Query(default=None),
    file_type: str | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SearchFacetsOut:
    """Conteggi facet sui documenti accessibili, escludendo il filtro tag attivo."""
    import uuid

    access = document_access_clause(current_user.id, current_user.role == "admin")
    statement = (
        select(Document, Project.name.label("project_name"))
        .outerjoin(Project, Document.project_id == Project.id)
        .where(
            Document.status == "ready",
            Document.is_current.is_(True),
            access,
        )
    )
    if document_id:
        statement = statement.where(Document.id == uuid.UUID(document_id))
    if project_id:
        statement = statement.where(Document.project_id == uuid.UUID(project_id))
    if file_type:
        statement = statement.where(Document.file_type == file_type)
    if date_from:
        statement = statement.where(Document.created_at >= date_from)
    if date_to:
        statement = statement.where(Document.created_at < date_to)

    rows = (await db.execute(statement)).all()
    by_tag: dict[str, int] = {}
    by_project: dict[str, int] = {}
    by_file_type: dict[str, int] = {}
    for document, project_name in rows:
        for tag in document.tags or []:
            by_tag[tag] = by_tag.get(tag, 0) + 1
        if document.project_id and project_name:
            by_project[project_name] = by_project.get(project_name, 0) + 1
        by_file_type[document.file_type] = by_file_type.get(document.file_type, 0) + 1
    return SearchFacetsOut(
        by_tag=dict(sorted(by_tag.items())),
        by_project=dict(sorted(by_project.items())),
        by_file_type=dict(sorted(by_file_type.items())),
    )
