import uuid

from fastapi import HTTPException
from sqlalchemy import or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Document, DocumentAcl, Project, ProjectMember, User


def document_access_clause(user_id: uuid.UUID, is_admin: bool):
    """Filtro SQL per documenti propri, condivisi in progetto o via ACL."""
    if is_admin:
        return true()
    shared = select(ProjectMember.project_id).where(ProjectMember.user_id == user_id)
    shared_documents = select(DocumentAcl.document_id).where(
        DocumentAcl.user_id == user_id
    )
    return or_(
        Document.owner_id == user_id,
        Document.project_id.in_(shared),
        Document.id.in_(shared_documents),
    )


async def get_accessible_document(
    db: AsyncSession, document_id: uuid.UUID, user: User
) -> Document:
    document = await db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Documento non trovato")
    if user.role == "admin" or document.owner_id == user.id:
        return document
    if document.project_id is not None:
        membership = await db.scalar(
            select(ProjectMember).where(
                ProjectMember.project_id == document.project_id,
                ProjectMember.user_id == user.id,
            )
        )
        if membership is not None:
            return document
    acl = await db.scalar(
        select(DocumentAcl).where(
            DocumentAcl.document_id == document_id,
            DocumentAcl.user_id == user.id,
        )
    )
    if acl is not None:
        return document
    raise HTTPException(status_code=404, detail="Documento non trovato")


async def can_manage_document(
    db: AsyncSession, document: Document, user: User
) -> bool:
    """Admin, proprietario del documento o admin del progetto possono gestire l'ACL."""
    if user.role == "admin" or document.owner_id == user.id:
        return True
    if document.project_id is not None:
        membership = await db.scalar(
            select(ProjectMember).where(
                ProjectMember.project_id == document.project_id,
                ProjectMember.user_id == user.id,
                ProjectMember.role == "admin",
            )
        )
        return membership is not None
    return False


async def require_document_write(
    db: AsyncSession, document: Document, user: User
) -> None:
    """Richiede proprietà, ruolo progetto elevato o ACL di scrittura."""
    if user.role == "admin" or document.owner_id == user.id:
        return
    if document.project_id is not None:
        membership = await db.scalar(
            select(ProjectMember).where(
                ProjectMember.project_id == document.project_id,
                ProjectMember.user_id == user.id,
                ProjectMember.role.in_(["admin", "owner"]),
            )
        )
        if membership is not None:
            return
    acl = await db.scalar(
        select(DocumentAcl).where(
            DocumentAcl.document_id == document.id,
            DocumentAcl.user_id == user.id,
            DocumentAcl.permission == "write",
        )
    )
    if acl is not None:
        return
    raise HTTPException(status_code=403, detail="Permesso di scrittura negato")


async def get_accessible_project(
    db: AsyncSession,
    project_id: uuid.UUID,
    user: User,
    owner_only: bool = False,
) -> Project:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Progetto non trovato")
    if user.role == "admin" or project.owner_id == user.id:
        return project
    if not owner_only:
        membership = await db.scalar(
            select(ProjectMember).where(
                ProjectMember.project_id == project_id,
                ProjectMember.user_id == user.id,
            )
        )
        if membership is not None:
            return project
    raise HTTPException(status_code=404, detail="Progetto non trovato")
