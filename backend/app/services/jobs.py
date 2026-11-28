import asyncio
import hashlib
import json
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import AsyncSessionLocal
from app.models import Chunk, Document, EvalRun, Job, SecurityFinding, User
from app.services.ingestion import Segment, chunk_segments, extract_segments
from app.services.ollama import embed
from app.services.privacy import (
    SanitizationError,
    cleanup_document_staging,
    cleanup_staging,
    sanitized_storage_path,
    sanitize_optional,
    sanitize_or_raise,
)
from app.services.security import scan_segments
from app.services.summary import summarize_and_tag

logger = logging.getLogger(__name__)


class JobCancelled(Exception):
    """Il job è stato annullato dall'utente prima del completamento."""


def sanitize_anonymous_segments(segments: list[Segment]) -> list[Segment]:
    """Anonimizza testo e metadati prima di chunking, security scan e DB."""
    return [
        replace(
            segment,
            content=sanitize_or_raise(segment.content),
            sheet_name=sanitize_optional(segment.sheet_name),
            section=sanitize_optional(segment.section),
        )
        for segment in segments
    ]


def _fingerprint(path: Path, payload: dict, security_reviewed: bool) -> str:
    """Identifica in modo deterministico l'esito di un'indicizzazione."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    descriptor = {
        "file_size": path.stat().st_size,
        "chunk_size": settings.chunk_size,
        "chunk_overlap": settings.chunk_overlap,
        "chunking_version": settings.rag_chunking_version,
        "focus": (payload.get("focus") or "")[:500],
        "security_reviewed": security_reviewed,
    }
    digest.update(json.dumps(descriptor, sort_keys=True).encode("utf-8"))
    return digest.hexdigest()


async def enqueue_job(
    db: AsyncSession,
    kind: str,
    *,
    document_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
    payload: dict | None = None,
) -> Job:
    """Crea un job persistente; il worker lo esegue anche dopo un riavvio."""
    job = Job(
        kind=kind,
        status="queued",
        progress=0,
        message="In coda",
        document_id=document_id,
        user_id=user_id,
        payload=payload or {},
        max_attempts=settings.job_max_attempts,
    )
    db.add(job)
    await db.flush()
    return job


async def _check_cancelled(db: AsyncSession, job: Job) -> None:
    """Legge il flag dal DB: la richiesta arriva da un'altra sessione."""
    requested = await db.scalar(
        select(Job.cancel_requested).where(Job.id == job.id)
    )
    if requested:
        raise JobCancelled("Job annullato dall'utente")


async def _set_progress(
    db: AsyncSession, job: Job, progress: int, message: str
) -> None:
    await _check_cancelled(db, job)
    job.progress = progress
    job.message = message[:255]
    await db.commit()


async def _run_process_job(db: AsyncSession, job: Job) -> None:
    document = await db.get(Document, job.document_id) if job.document_id else None
    if document is None:
        raise ValueError("Documento non trovato")

    payload = job.payload or {}
    if settings.privacy_anon:
        # Il focus arriva dall'utente: va sanificato anche prima del job payload.
        payload = dict(payload)
        payload["focus"] = sanitize_or_raise(str(payload.get("focus") or "")) or None
    focus = payload.get("focus") or document.summary_focus
    if settings.privacy_anon and focus:
        focus = sanitize_or_raise(focus)
    skip_security = bool(payload.get("skip_security", False))
    source = Path(document.stored_path)
    # Con un file grezzo in staging non esiste ancora un fingerprint stabile:
    # verrà calcolato dopo aver scritto la copia sanificata.
    anon_source_ready = settings.privacy_anon and source.name.endswith(".anon.txt")
    fingerprint = (
        ""
        if settings.privacy_anon and not anon_source_ready
        else _fingerprint(source, payload, bool(document.security_reviewed))
    )
    # Un riavvio o un retry non devono rigenerare embedding già completati.
    if (
        fingerprint
        and document.status == "ready"
        and document.index_fingerprint == fingerprint
        and await db.scalar(
            select(Chunk.id).where(Chunk.document_id == document.id).limit(1)
        )
        is not None
    ):
        document.summary_focus = focus[:500] if focus else document.summary_focus
        await db.commit()
        await _set_progress(db, job, 100, "Indicizzazione già aggiornata")
        return

    document.status = "processing"
    document.error = None
    document.index_fingerprint = None
    if focus:
        document.summary_focus = focus[:500]
    await _set_progress(db, job, 5, "Preparazione...")
    await db.execute(delete(Chunk).where(Chunk.document_id == document.id))
    if not skip_security:
        await db.execute(
            delete(SecurityFinding).where(SecurityFinding.document_id == document.id)
        )
    await db.commit()

    await _set_progress(db, job, 15, "Estrazione del testo...")
    segments, page_count, used_ocr = extract_segments(
        Path(document.stored_path), document.file_type
    )

    # Punto di non ritorno della modalità anonima: tutto il testo viene
    # sanificato prima di chunking, embedding, riassunto e persistenza.
    if settings.privacy_anon and not anon_source_ready:
        await _set_progress(db, job, 25, "Anonimizzazione del contenuto...")
        try:
            segments = sanitize_anonymous_segments(segments)
        except SanitizationError as exc:
            document.status = "needs_review"
            document.error = str(exc)
            await db.commit()
            raise
        safe_path = sanitized_storage_path(document.id)
        safe_path.parent.mkdir(parents=True, exist_ok=True)
        safe_path.write_text(
            "\n\n".join(segment.content for segment in segments), encoding="utf-8"
        )
        document.stored_path = str(safe_path)
        document.file_type = "txt"
        document.filename = Path(document.filename).with_suffix(".txt").name
        # Ora esiste una sorgente stabile anche per i retry.
        fingerprint = _fingerprint(
            safe_path, payload, bool(document.security_reviewed)
        )
        await db.commit()

    drafts = chunk_segments(segments)
    if not drafts:
        raise ValueError("Nessun testo utilizzabile estratto dal documento")
    document.page_count = page_count
    document.used_ocr = used_ocr
    await db.commit()

    if not skip_security:
        await _set_progress(db, job, 35, "Analisi di sicurezza...")
        findings = scan_segments(segments)
        for finding in findings:
            db.add(
                SecurityFinding(
                    document_id=document.id,
                    kind=finding.kind,
                    severity=finding.severity,
                    location=finding.location,
                    snippet=finding.snippet,
                )
            )
        await db.commit()
        blocking = [item for item in findings if item.severity == "high"]
        if blocking and not document.security_reviewed:
            document.status = "needs_review"
            document.error = (
                "Rilevate informazioni sensibili: conferma la revisione prima "
                "dell'indicizzazione."
            )
            document.processed_at = None
            job.status = "done"
            job.progress = 100
            job.message = "In attesa di revisione sicurezza"
            job.finished_at = datetime.now(timezone.utc)
            await db.commit()
            return

    await _set_progress(db, job, 55, "Riassunto e tag...")
    document.summary, document.tags = await summarize_and_tag(
        document.filename, drafts, focus=focus
    )
    await db.commit()

    total = len(drafts)
    for offset in range(0, total, 16):
        batch = drafts[offset : offset + 16]
        vectors = await embed([draft.content for draft in batch])
        for index, (draft, vector) in enumerate(zip(batch, vectors)):
            db.add(
                Chunk(
                    document_id=document.id,
                    content=draft.content,
                    chunk_index=offset + index,
                    location=draft.location,
                    page_number=draft.page_number,
                    sheet_name=draft.sheet_name,
                    paragraph_index=draft.paragraph_index,
                    row_number=draft.row_number,
                    embedding=vector,
                )
            )
        await db.commit()
        done = min(offset + 16, total)
        await _set_progress(db, job, 55 + int(40 * done / max(total, 1)), "Indicizzazione...")

    document.status = "ready"
    document.error = None
    document.index_fingerprint = fingerprint
    document.processed_at = datetime.now(timezone.utc)
    await db.commit()


async def _run_summary_job(db: AsyncSession, job: Job) -> None:
    document = await db.get(Document, job.document_id) if job.document_id else None
    if document is None:
        raise ValueError("Documento non trovato")
    focus = (job.payload or {}).get("focus")
    if focus and settings.privacy_anon:
        focus = sanitize_or_raise(str(focus))
    if not focus:
        raise ValueError("Focus mancante")

    await _set_progress(db, job, 20, "Rilettura del documento...")
    segments, _, _ = extract_segments(Path(document.stored_path), document.file_type)
    drafts = chunk_segments(segments)
    if not drafts:
        raise ValueError("Nessun testo utilizzabile estratto dal documento")
    await _set_progress(db, job, 60, "Generazione del riassunto mirato...")
    document.summary, document.tags = await summarize_and_tag(
        document.filename, drafts, focus=focus
    )
    document.summary_focus = focus[:500]
    await db.commit()


async def _progress(db: AsyncSession, job: Job) -> Callable[[int, str], Awaitable[None]]:
    async def update(value: int, message: str) -> None:
        await _set_progress(db, job, value, message)
    return update


async def _run_eval_generate_job(db: AsyncSession, job: Job) -> None:
    # Import locale: il motore eval usa a sua volta servizi condivisi con il worker.
    from app.services.rag_eval import generate_cases

    payload = job.payload or {}
    user = await db.get(User, job.user_id) if job.user_id else None
    if user is None:
        raise ValueError("Utente del job non trovato")
    document_id = uuid.UUID(str(payload.get("document_id", "")))
    group_name = str(payload.get("group_name") or "generale")
    if settings.privacy_anon:
        group_name = sanitize_or_raise(group_name)
    created = await generate_cases(
        db,
        user,
        document_id,
        int(payload.get("count", 20)),
        group_name,
        progress=await _progress(db, job),
    )
    job.message = f"Generati {created} casi di test"


async def _run_eval_job(db: AsyncSession, job: Job) -> None:
    from app.services.rag_eval import run_evaluation

    payload = job.payload or {}
    user = await db.get(User, job.user_id) if job.user_id else None
    if user is None:
        raise ValueError("Utente del job non trovato")
    run_id = uuid.UUID(str(payload.get("run_id", "")))
    run = await db.get(EvalRun, run_id)
    if run is None:
        raise ValueError("Benchmark non trovato")
    await run_evaluation(db, run, user, progress=await _progress(db, job))


async def run_job(db: AsyncSession, job: Job) -> None:
    """Esegue un job, aggiornando tentativi, progresso ed errori."""
    job.status = "running"
    job.started_at = job.started_at or datetime.now(timezone.utc)
    job.attempts += 1
    job.error = None

    try:
        # Anche il checkpoint iniziale deve rispettare l'annullamento: se il job
        # viene cancellato prima del primo progresso, JobCancelled va gestito
        # qui e non dal loop generico del worker.
        await _set_progress(db, job, 1, "Avvio...")
        if job.kind == "process":
            await _run_process_job(db, job)
        elif job.kind == "summary":
            await _run_summary_job(db, job)
        elif job.kind == "eval_generate":
            await _run_eval_generate_job(db, job)
        elif job.kind == "eval_run":
            await _run_eval_job(db, job)
        else:
            raise ValueError(f"Tipo di job sconosciuto: {job.kind}")
        job.status = "done"
        job.progress = 100
        job.message = "Completato"
    except JobCancelled as exc:
        logger.info("Job %s annullato", job.id)
        job.status = "done"
        job.message = "Annullato"
        job.error = None
        job.finished_at = datetime.now(timezone.utc)
        if job.kind == "eval_run" and (job.payload or {}).get("run_id"):
            run = await db.get(EvalRun, uuid.UUID(str(job.payload["run_id"])))
            if run is not None and run.status not in {"completed", "failed"}:
                run.status = "failed"
                run.error = "Benchmark annullato dall'utente"
                run.finished_at = datetime.now(timezone.utc)
    except Exception as exc:  # noqa: BLE001 - il fallimento viene persistito
        if settings.privacy_anon:
            # Traceback e messaggi possono contenere testo del documento: in anon
            # non finiscono né nei log né nella colonna error.
            logger.error("Job %s (%s) fallito", job.id, job.kind)
            try:
                job.error = sanitize_or_raise(str(exc))[:1000]
            except SanitizationError:
                job.error = "Elaborazione bloccata: anonimizzazione non riuscita"
        else:
            logger.exception("Job %s (%s) fallito", job.id, job.kind)
            job.error = str(exc)[:1000]
        if job.kind == "eval_run" and (job.payload or {}).get("run_id"):
            run = await db.get(EvalRun, uuid.UUID(str(job.payload["run_id"])))
            if run is not None:
                run.status = "failed"
                run.error = job.error
                run.finished_at = datetime.now(timezone.utc)
        if job.attempts < job.max_attempts:
            job.status = "queued"
            job.message = f"Nuovo tentativo: {job.error[:120]}"
            job.progress = 0
            job.started_at = None
        else:
            job.status = "failed"
            job.message = "Fallito dopo tutti i tentativi"
            if job.document_id:
                document = await db.get(Document, job.document_id)
                if document is not None:
                    document.status = "failed"
                    document.error = job.error
    job.finished_at = (
        datetime.now(timezone.utc) if job.status in {"done", "failed"} else None
    )
    await db.commit()

    # Il grezzo non può sopravvivere al job, nemmeno dopo che stored_path è
    # stato sostituito dalla copia sanificata.
    if settings.privacy_anon and job.document_id:
        try:
            cleanup_document_staging(job.document_id)
        except Exception:  # noqa: BLE001 - pulizia best-effort, senza log PII
            logger.error("Pulizia staging non riuscita per il job %s", job.id)


async def claim_next_job(db: AsyncSession) -> Job | None:
    result = await db.scalars(
        select(Job)
        .where(Job.status == "queued")
        .order_by(Job.created_at.asc())
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    return result.first()


async def worker_loop() -> None:
    """Worker in-process: elabora la coda finché il backend è attivo."""
    last_cleanup = time.monotonic()
    while True:
        try:
            async with AsyncSessionLocal() as db:
                if settings.privacy_anon and (
                    time.monotonic() - last_cleanup
                    >= settings.staging_cleanup_interval_seconds
                ):
                    active_ids = (
                        await db.scalars(
                            select(Job.document_id).where(
                                Job.status.in_(("queued", "running")),
                                Job.document_id.is_not(None),
                            )
                        )
                    ).all()
                    preserve = {str(document_id) for document_id in active_ids}
                    removed = await asyncio.to_thread(cleanup_staging, None, preserve)
                    last_cleanup = time.monotonic()
                    if removed:
                        logger.info("Rimossi %d file di staging scaduti", removed)
                job = await claim_next_job(db)
                if job is not None:
                    await run_job(db, job)
                    continue
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - il worker non deve mai fermarsi
            if settings.privacy_anon:
                logger.error("Errore nel worker job; nuovo tentativo tra un secondo")
            else:
                logger.exception("Errore nel worker job; nuovo tentativo tra un secondo")
        await asyncio.sleep(settings.job_poll_seconds)
