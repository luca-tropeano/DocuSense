import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models import Document, Project, ProjectMember, User
from app.schemas import (
    MessageAck,
    ProjectIn,
    ProjectMemberIn,
    ProjectMemberOut,
    ProjectOut,
)
from app.services.access import get_accessible_project
from app.services.accounts import account_email
from app.services.privacy import sanitize_or_raise

router = APIRouter(prefix="/projects", tags=["progetti"])


async def project_out(db: AsyncSession, project: Project, user: User) -> ProjectOut:
    document_count = await db.scalar(
        select(func.count())
        .select_from(Document)
        .where(Document.project_id == project.id, Document.is_current.is_(True))
    )
    member_count = await db.scalar(
        select(func.count())
        .select_from(ProjectMember)
        .where(ProjectMember.project_id == project.id)
    )
    return ProjectOut.model_validate(project).model_copy(
        update={
            "document_count": document_count or 0,
            "member_count": member_count or 0,
            "is_owner": project.owner_id == user.id,
        }
    )


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectOut:
    project = Project(
        name=sanitize_or_raise(payload.name.strip()),
        description=(
            sanitize_or_raise(payload.description) if payload.description else None
        ),
        owner_id=current_user.id,
    )
    db.add(project)
    await db.flush()
    db.add(
        ProjectMember(
            project_id=project.id,
            user_id=current_user.id,
            role="owner",
        )
    )
    await db.commit()
    await db.refresh(project)
    return await project_out(db, project, current_user)


@router.get("", response_model=list[ProjectOut])
async def list_projects(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ProjectOut]:
    stmt = select(Project)
    if current_user.role != "admin":
        stmt = stmt.where(
            or_(
                Project.owner_id == current_user.id,
                Project.id.in_(
                    select(ProjectMember.project_id).where(
                        ProjectMember.user_id == current_user.id
                    )
                ),
            )
        )
    projects = (await db.scalars(stmt.order_by(Project.created_at.desc()))).all()
    return [await project_out(db, project, current_user) for project in projects]


@router.get("/{project_id}", response_model=ProjectOut)
async def get_project(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectOut:
    project = await get_accessible_project(db, project_id, current_user)
    return await project_out(db, project, current_user)


@router.get("/{project_id}/members", response_model=list[ProjectMemberOut])
async def list_members(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ProjectMemberOut]:
    await get_accessible_project(db, project_id, current_user)
    rows = (
        await db.execute(
            select(ProjectMember, User.email, User.full_name)
            .join(User, ProjectMember.user_id == User.id)
            .where(ProjectMember.project_id == project_id)
            .order_by(ProjectMember.created_at.asc())
        )
    ).all()
    return [
        ProjectMemberOut.model_validate(
            {
                "user_id": member.user_id,
                "role": member.role,
                "created_at": member.created_at,
                "email": email,
                "full_name": full_name,
            }
        )
        for member, email, full_name in rows
    ]


@router.post("/{project_id}/members", response_model=list[ProjectMemberOut])
async def add_member(
    project_id: uuid.UUID,
    payload: ProjectMemberIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ProjectMemberOut]:
    project = await get_accessible_project(db, project_id, current_user, owner_only=True)
    user = await db.scalar(
        select(User).where(User.email == account_email(payload.email))
    )
    if user is None:
        raise HTTPException(status_code=404, detail="Utente non trovato")
    if user.id == project.owner_id:
        raise HTTPException(status_code=400, detail="Il proprietario è già membro del progetto")

    existing = await db.get(
        ProjectMember, (project_id, user.id)
    )
    if existing is None:
        db.add(
            ProjectMember(
                project_id=project_id,
                user_id=user.id,
                role=payload.role,
            )
        )
        await db.commit()

    rows = (
        await db.execute(
            select(ProjectMember, User.email, User.full_name)
            .join(User, ProjectMember.user_id == User.id)
            .where(ProjectMember.project_id == project_id)
            .order_by(ProjectMember.created_at.asc())
        )
    ).all()
    return [
        ProjectMemberOut.model_validate(
            {
                "user_id": member.user_id,
                "role": member.role,
                "created_at": member.created_at,
                "email": email,
                "full_name": full_name,
            }
        )
        for member, email, full_name in rows
    ]


@router.delete("/{project_id}/members/{user_id}", response_model=MessageAck)
async def remove_member(
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageAck:
    project = await get_accessible_project(db, project_id, current_user, owner_only=True)
    if user_id == project.owner_id:
        raise HTTPException(status_code=400, detail="Impossibile rimuovere il proprietario")
    membership = await db.get(ProjectMember, (project_id, user_id))
    if membership is None:
        raise HTTPException(status_code=404, detail="Membro non trovato")
    await db.delete(membership)
    await db.commit()
    return MessageAck(message="Membro rimosso dal progetto")


@router.delete("/{project_id}", response_model=MessageAck)
async def delete_project(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageAck:
    project = await get_accessible_project(db, project_id, current_user, owner_only=True)
    await db.delete(project)
    await db.commit()
    return MessageAck(message="Progetto eliminato")
