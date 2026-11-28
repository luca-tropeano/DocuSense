import asyncio
import shutil
import subprocess
import uuid
from pathlib import Path
from urllib.parse import quote

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.deps import get_current_user, get_current_user_from_query
from app.models import Chunk, Document, DocumentAcl, Project, SecurityFinding, User
from app.schemas import (
    AclEntryIn,
    AclEntryOut,
    DocumentOut,
    DocumentPreviewOut,
    MessageAck,
    PreviewChunkOut,
    RenameIn,
    SecurityFindingOut,
    SummaryIn,
)
from app.services.access import (
    can_manage_document,
    document_access_clause,
    get_accessible_document,
    get_accessible_project,
    require_document_write,
)
from app.services.accounts import account_email
from app.services.audit import record_audit
from app.services.ingestion import SUPPORTED_EXTENSIONS
from app.services.privacy import (
    SanitizationError,
    sanitize_filename,
    sanitize_or_raise,
    staging_path,
)
from app.services.jobs import enqueue_job
from app.services.preview import render_page, render_to_pdf
from app.services.secure_storage import (
    StorageEncryptionError,
    read_decrypted,
    validate_storage_key,
    write_encrypted,
)

router = APIRouter(prefix="/documents", tags=["documenti"])

MEDIA_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "txt": "text/plain; charset=utf-8",
}


def _read_file_or_503(path: Path) -> bytes:
    try:
        return read_decrypted(path)
    except StorageEncryptionError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None


def _download_name(document: Document, converted_pdf: bool = False) -> str:
    name = document.filename.replace("\\", "/").rsplit("/", 1)[-1]
    if converted_pdf:
        name = f"{Path(name).stem}.pdf" if name else "documento.pdf"
    return name


async def document_out(
    db: AsyncSession, document: Document, job_id: uuid.UUID | None = None
) -> DocumentOut:
    chunk_count = await db.scalar(
        select(func.count()).select_from(Chunk).where(Chunk.document_id == document.id)
    )
    finding_count = await db.scalar(
        select(func.count())
        .select_from(SecurityFinding)
        .where(SecurityFinding.document_id == document.id)
    )
    project_name = None
    if document.project_id:
        project_name = await db.scalar(
            select(Project.name).where(Project.id == document.project_id)
        )
    return DocumentOut.model_validate(document).model_copy(
        update={
            "chunk_count": chunk_count or 0,
            "finding_count": finding_count or 0,
            "project_name": project_name,
            "summary": document.summary,
            "summary_focus": document.summary_focus,
            "tags": document.tags or [],
            "job_id": job_id,
        }
    )


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    project_id: uuid.UUID | None = Form(None),
    focus: str | None = Form(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentOut:
    original_name = file.filename or "documento"
    extension = original_name.rsplit(".", 1)[-1].lower() if "." in original_name else ""
    if extension not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Formato non supportato. Carica un file PDF, DOCX, XLSX o TXT.",
        )

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Il file è vuoto")
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(
            status_code=413,
            detail=f"Il file supera il limite di {settings.max_upload_mb} MB",
        )

    if project_id is not None:
        await get_accessible_project(db, project_id, current_user)

    # In non anon l'originale può essere salvato solo cifrato: senza chiave
    # valida il caricamento viene bloccato invece di scrivere chiari su disco.
    if not settings.privacy_anon:
        try:
            validate_storage_key()
        except StorageEncryptionError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from None

    # In anon il nome file e il focus sono sanificati PRIMA di qualsiasi
    # scrittura su DB, audit o job. Se non è possibile, si blocca tutto.
    try:
        display_name = (
            sanitize_filename(original_name) if settings.privacy_anon else original_name
        )
        clean_focus = " ".join((focus or "").split())[:500] or None
        clean_focus = sanitize_or_raise(clean_focus) if clean_focus else None
    except SanitizationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None

    scope = select(Document).where(
        Document.filename == display_name, Document.is_current.is_(True)
    )
    if project_id is not None:
        scope = scope.where(Document.project_id == project_id)
    else:
        scope = scope.where(
            Document.project_id.is_(None), Document.owner_id == current_user.id
        )
    previous = (await db.scalars(scope.order_by(Document.version.desc()).limit(1))).first()

    document = Document(
        owner_id=current_user.id,
        project_id=project_id,
        parent_document_id=previous.id if previous else None,
        filename=display_name,
        file_type=extension,
        size_bytes=len(content),
        status="pending",
        stored_path="",
        version=(previous.version + 1) if previous else 1,
        is_current=True,
        summary_focus=clean_focus,
    )
    if previous is not None:
        previous.is_current = False

    db.add(document)
    await db.flush()

    # In anon il grezzo resta solo in una cartella di staging e il job lo
    # elimina sempre; la copia persistente conterrà soltanto testo sanificato.
    destination = (
        staging_path(document.id, extension)
        if settings.privacy_anon
        else Path(settings.upload_dir) / f"{document.id}.{extension}"
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        if settings.privacy_anon:
            destination.write_bytes(content)
        else:
            write_encrypted(destination, content)
    except StorageEncryptionError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    document.stored_path = str(destination)

    record_audit(
        db,
        current_user,
        "document.upload",
        target_type="document",
        target_id=document.id,
        detail={
            "filename": display_name,
            "version": document.version,
            "focus": document.summary_focus,
        },
        request=request,
    )
    job = await enqueue_job(
        db,
        "process",
        document_id=document.id,
        user_id=current_user.id,
        payload={"focus": clean_focus, "skip_security": False},
    )
    await db.commit()
    await db.refresh(document)
    return await document_out(db, document, job_id=job.id)


@router.get("", response_model=list[DocumentOut])
async def list_documents(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[DocumentOut]:
    stmt = (
        select(Document)
        .where(
            Document.is_current.is_(True),
            document_access_clause(current_user.id, current_user.role == "admin"),
        )
        .order_by(Document.created_at.desc())
    )
    documents = (await db.scalars(stmt)).all()
    return [await document_out(db, document) for document in documents]


@router.get("/{document_id}", response_model=DocumentOut)
async def get_document(
    document_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentOut:
    document = await get_accessible_document(db, document_id, current_user)
    record_audit(
        db,
        current_user,
        "document.read",
        target_type="document",
        target_id=document.id,
        detail={"filename": document.filename},
        request=request,
    )
    await db.commit()
    return await document_out(db, document)


@router.get("/{document_id}/versions", response_model=list[DocumentOut])
async def document_versions(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[DocumentOut]:
    document = await get_accessible_document(db, document_id, current_user)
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
    root = document
    while root.parent_document_id is not None:
        parent = await db.get(Document, root.parent_document_id)
        if parent is None:
            break
        root = parent

    all_versions = [root]
    queue = [root]
    while queue:
        node = queue.pop(0)
        children = (
            await db.scalars(
                select(Document).where(Document.parent_document_id == node.id)
            )
        ).all()
        all_versions.extend(children)
        queue.extend(children)

    for item in all_versions:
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


@router.get("/{document_id}/security", response_model=list[SecurityFindingOut])
async def document_security(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SecurityFindingOut]:
    document = await get_accessible_document(db, document_id, current_user)
    rows = (
        await db.execute(
            select(SecurityFinding, Document.filename)
            .join(Document, SecurityFinding.document_id == Document.id)
            .where(SecurityFinding.document_id == document.id)
            .order_by(SecurityFinding.created_at.desc())
        )
    ).all()
    return [
        SecurityFindingOut.model_validate(finding).model_copy(
            update={"document_filename": filename}
        )
        for finding, filename in rows
    ]


@router.post("/{document_id}/security/acknowledge", response_model=MessageAck)
async def acknowledge_security(
    document_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageAck:
    document = await get_accessible_document(db, document_id, current_user)
    await require_document_write(db, document, current_user)
    document.security_reviewed = True
    record_audit(
        db,
        current_user,
        "document.security.acknowledge",
        target_type="document",
        target_id=document.id,
        request=request,
    )
    await enqueue_job(
        db,
        "process",
        document_id=document.id,
        user_id=current_user.id,
        payload={"skip_security": True, "focus": document.summary_focus},
    )
    await db.commit()
    return MessageAck(message="Revisione confermata: indicizzazione in coda")


@router.get("/{document_id}/file")
async def get_document_file(
    document_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Restituisce il file originale per l'anteprima delle citazioni."""
    if not settings.preview_enabled:
        raise HTTPException(status_code=403, detail="Anteprima disabilitata")
    document = await get_accessible_document(db, document_id, current_user)
    record_audit(
        db,
        current_user,
        "document.download",
        target_type="document",
        target_id=document.id,
        detail={"filename": document.filename},
        request=request,
    )
    await db.commit()
    path = Path(document.stored_path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="File non disponibile")
    return Response(
        content=_read_file_or_503(path),
        media_type=MEDIA_TYPES.get(document.file_type, "application/octet-stream"),
        headers={
            "Content-Disposition": (
                f"attachment; filename*=UTF-8''{quote(_download_name(document), safe='')}"
            )
        },
    )


@router.get("/{document_id}/render")
async def document_render(
    document_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user_from_query),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Restituisce il documento da mostrare: PDF/TXT originali, DOCX/XLSX in PDF."""
    if not settings.preview_enabled:
        raise HTTPException(status_code=403, detail="Anteprima disabilitata")
    document = await get_accessible_document(db, document_id, current_user)
    source = Path(document.stored_path)
    if not source.is_file():
        raise HTTPException(status_code=404, detail="File non disponibile")

    header_format = "pdf"
    if document.file_type in {"docx", "xlsx"}:
        try:
            content = await render_to_pdf(source, document.id)
        except (
            RuntimeError,
            FileNotFoundError,
            StorageEncryptionError,
            subprocess.TimeoutExpired,
        ) as exc:
            raise HTTPException(
                status_code=503,
                detail="Anteprima non disponibile per questo formato.",
            ) from exc
    else:
        content = _read_file_or_503(source)
        if document.file_type == "txt":
            header_format = "text"

    record_audit(
        db,
        current_user,
        "document.render",
        target_type="document",
        target_id=document.id,
        detail={"format": header_format},
        request=request,
    )
    await db.commit()
    media_type = (
        "text/plain; charset=utf-8"
        if header_format == "text"
        else "application/pdf"
    )
    preview_name = _download_name(document, document.file_type in {"docx", "xlsx"})
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "X-Preview-Format": header_format,
            "Content-Disposition": (
                f"inline; filename*=UTF-8''{quote(preview_name, safe='')}"
            ),
        },
    )


@router.get("/{document_id}/pages/{page_number}")
async def document_page(
    document_id: uuid.UUID,
    page_number: int,
    request: Request,
    current_user: User = Depends(get_current_user_from_query),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Pagina del documento come immagine PNG per l'anteprima visiva."""
    if not settings.preview_enabled:
        raise HTTPException(status_code=403, detail="Anteprima disabilitata")
    document = await get_accessible_document(db, document_id, current_user)
    if document.file_type == "txt":
        raise HTTPException(status_code=404, detail="Il testo non ha pagine renderizzate")

    source = Path(document.stored_path)
    if not source.is_file():
        raise HTTPException(status_code=404, detail="File non disponibile")
    if document.file_type in {"docx", "xlsx"}:
        try:
            data = await render_to_pdf(source, document.id)
        except (
            RuntimeError,
            FileNotFoundError,
            StorageEncryptionError,
            subprocess.TimeoutExpired,
        ) as exc:
            raise HTTPException(
                status_code=503,
                detail="Anteprima non disponibile per questo formato.",
            ) from exc
    else:
        data = _read_file_or_503(source)

    try:
        image = await asyncio.to_thread(render_page, data, page_number)
    except (IndexError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail="Pagina non disponibile") from exc

    record_audit(
        db,
        current_user,
        "document.render_page",
        target_type="document",
        target_id=document.id,
        detail={"page": page_number},
        request=request,
    )
    await db.commit()
    return Response(
        content=image,
        media_type="image/png",
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.get("/{document_id}/preview", response_model=DocumentPreviewOut)
async def document_preview(
    document_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentPreviewOut:
    """Anteprima testuale del documento, usata dal pannello chat contestuale."""
    document = await get_accessible_document(db, document_id, current_user)
    rows = (
        await db.scalars(
            select(Chunk)
            .where(Chunk.document_id == document.id)
            .order_by(Chunk.chunk_index.asc())
            .limit(40)
        )
    ).all()
    record_audit(
        db,
        current_user,
        "document.preview",
        target_type="document",
        target_id=document.id,
        request=request,
    )
    await db.commit()
    return DocumentPreviewOut(
        document_id=document.id,
        filename=document.filename,
        file_type=document.file_type,
        page_count=document.page_count,
        summary=document.summary,
        summary_focus=document.summary_focus,
        tags=document.tags or [],
        chunks=[
            PreviewChunkOut(
                content=chunk.content,
                location=chunk.location,
                page_number=chunk.page_number,
                sheet_name=chunk.sheet_name,
                paragraph_index=chunk.paragraph_index,
                row_number=chunk.row_number,
            )
            for chunk in rows
        ],
    )


@router.post("/{document_id}/summary/regenerate", response_model=MessageAck)
async def regenerate_summary(
    document_id: uuid.UUID,
    payload: SummaryIn,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageAck:
    document = await get_accessible_document(db, document_id, current_user)
    await require_document_write(db, document, current_user)
    if document.status != "ready":
        raise HTTPException(status_code=409, detail="Il documento non è ancora pronto")
    focus = sanitize_or_raise(" ".join(payload.focus.split())[:500])
    await enqueue_job(
        db,
        "summary",
        document_id=document.id,
        user_id=current_user.id,
        payload={"focus": focus},
    )
    record_audit(
        db,
        current_user,
        "document.summary.regenerate",
        target_type="document",
        target_id=document.id,
        detail={"focus": focus},
        request=request,
    )
    await db.commit()
    return MessageAck(message="Riassunto mirato rigenerato in coda")


@router.patch("/{document_id}", response_model=DocumentOut)
async def rename_document(
    document_id: uuid.UUID,
    payload: RenameIn,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentOut:
    document = await get_accessible_document(db, document_id, current_user)
    await require_document_write(db, document, current_user)
    previous_name = document.filename
    document.filename = (
        sanitize_filename(payload.filename.strip())
        if settings.privacy_anon
        else sanitize_or_raise(payload.filename.strip())
    )
    record_audit(
        db,
        current_user,
        "document.rename",
        target_type="document",
        target_id=document.id,
        detail={"from": previous_name, "to": document.filename},
        request=request,
    )
    await db.commit()
    await db.refresh(document)
    return await document_out(db, document)


@router.delete("/{document_id}", response_model=MessageAck)
async def delete_document(
    document_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageAck:
    document = await get_accessible_document(db, document_id, current_user)
    await require_document_write(db, document, current_user)
    record_audit(
        db,
        current_user,
        "document.delete",
        target_type="document",
        target_id=document.id,
        detail={"filename": document.filename},
        request=request,
    )

    if document.parent_document_id is not None:
        parent = await db.get(Document, document.parent_document_id)
        if parent is not None:
            parent.is_current = True

    Path(document.stored_path).unlink(missing_ok=True)
    shutil.rmtree(Path(settings.upload_dir) / "preview" / str(document.id), ignore_errors=True)
    await db.delete(document)
    await db.commit()
    return MessageAck(message="Documento eliminato")


def _acl_out(entry: DocumentAcl, email: str, full_name: str | None) -> AclEntryOut:
    return AclEntryOut(
        id=entry.id,
        document_id=entry.document_id,
        user_id=entry.user_id,
        email=email,
        full_name=full_name,
        permission=entry.permission,
        created_at=entry.created_at,
    )


@router.get("/{document_id}/acl", response_model=list[AclEntryOut])
async def list_acl(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[AclEntryOut]:
    document = await get_accessible_document(db, document_id, current_user)
    rows = (
        await db.execute(
            select(DocumentAcl, User.email, User.full_name)
            .join(User, DocumentAcl.user_id == User.id)
            .where(DocumentAcl.document_id == document.id)
            .order_by(DocumentAcl.created_at.asc())
        )
    ).all()
    return [_acl_out(entry, email, full_name) for entry, email, full_name in rows]


@router.post(
    "/{document_id}/acl", response_model=AclEntryOut, status_code=status.HTTP_201_CREATED
)
async def grant_acl(
    document_id: uuid.UUID,
    payload: AclEntryIn,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AclEntryOut:
    document = await get_accessible_document(db, document_id, current_user)
    if not await can_manage_document(db, document, current_user):
        raise HTTPException(status_code=403, detail="Permesso negato su questo documento")

    email = account_email(payload.email)
    target = await db.scalar(select(User).where(User.email == email))
    if target is None:
        raise HTTPException(status_code=404, detail="Utente non trovato")
    if target.id == document.owner_id:
        raise HTTPException(status_code=400, detail="Il proprietario ha già accesso completo")

    entry = await db.scalar(
        select(DocumentAcl).where(
            DocumentAcl.document_id == document.id,
            DocumentAcl.user_id == target.id,
            DocumentAcl.permission == payload.permission,
        )
    )
    if entry is None:
        entry = DocumentAcl(
            document_id=document.id,
            user_id=target.id,
            permission=payload.permission,
        )
        db.add(entry)
    await db.flush()
    await db.refresh(entry)

    record_audit(
        db,
        current_user,
        "document.acl.grant",
        target_type="document",
        target_id=document.id,
        detail={"email": email, "permission": payload.permission},
        request=request,
    )
    await db.commit()
    return _acl_out(entry, target.email, target.full_name)


@router.delete("/{document_id}/acl/{user_id}", response_model=MessageAck)
async def revoke_acl(
    document_id: uuid.UUID,
    user_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageAck:
    document = await get_accessible_document(db, document_id, current_user)
    if not await can_manage_document(db, document, current_user):
        raise HTTPException(status_code=403, detail="Permesso negato su questo documento")

    entries = (
        await db.scalars(
            select(DocumentAcl).where(
                DocumentAcl.document_id == document.id,
                DocumentAcl.user_id == user_id,
            )
        )
    ).all()
    if not entries:
        raise HTTPException(status_code=404, detail="Permesso non trovato")
    for entry in entries:
        await db.delete(entry)

    record_audit(
        db,
        current_user,
        "document.acl.revoke",
        target_type="document",
        target_id=document.id,
        detail={"user_id": str(user_id)},
        request=request,
    )
    await db.commit()
    return MessageAck(message="Permesso rimosso")
