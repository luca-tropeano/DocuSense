"""Versionamento e ripristino dei documenti."""

import uuid

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models import Document, User
from app.routers.documents.common import document_out
from app.routers.documents.router import router
from app.schemas import DocumentOut, MessageAck
from app.services.access import get_accessible_document, require_document_write
from app.services.audit import record_audit


async def _version_tree(db: AsyncSession, document: Document) -> list[Document]:
    """Restituisce tutte le versioni collegate partendo dalla radice."""
    root = document
    while root.parent_document_id is not None:
        parent = await db.get(Document, root.parent_document_id)
        if parent is None:
            break
        root = parent

    chain: list[Document] = []
    queue = [root]
    while queue:
        node = queue.pop(0)
        chain.append(node)
        children = (
            await db.scalars(
                select(Document)
                .where(Document.parent_document_id == node.id)
                .order_by(Document.version.asc())
            )
        ).all()
        queue.extend(children)
    return chain


@router.get("/{document_id}/versions", response_model=list[DocumentOut])
async def document_versions(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[DocumentOut]:
    document = await get_accessible_document(db, document_id, current_user)
    chain = await _version_tree(db, document)
    return [await document_out(db, item) for item in chain]


@router.post("/{document_id}/restore", response_model=MessageAck)
async def restore_version(
    document_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageAck:
    document = await get_accessible_document(db, document_id, current_user)
    await require_document_write(db, document, current_user)
    for item in await _version_tree(db, document):
        item.is_current = item.id == document.id
    record_audit(
        db,
        current_user,
        "document.restore",
        target_type="document",
        target_id=document.id,
        detail={"version": document.version},
        request=request,
    )
    await db.commit()
    return MessageAck(message=f"Versione {document.version} ripristinata")
