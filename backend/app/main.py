import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import settings
from app.database import AsyncSessionLocal, get_db, init_db
from app.models import Job, User
from app.observability import ObservabilityMiddleware
from app.routers import (
    admin,
    audit,
    auth,
    chat,
    documents,
    engineering,
    eval,
    intelligence,
    jobs,
    observability,
    oauth,
    projects,
    rag_eval,
    search,
    security,
)
from app.services.accounts import ensure_anonymous_accounts
from app.services.jobs import worker_loop
from app.services.ollama import close_client, ensure_models, is_ready
from app.services.privacy import cleanup_staging
from app.services.secure_storage import migrate_legacy_originals
from app.services.setup import setup_required, setup_status

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.require_https_public_urls()
    # In non anon gli originali vengono cifrati: senza chiave il backend non
    # parte, e i file legacy vengono convertiti senza cambiare i path del DB.
    migrated = 0
    if settings.storage_encryption_required:
        migrated = await asyncio.to_thread(migrate_legacy_originals)
    if migrated:
        logger.info("Cifrati %d originali precedentemente in chiaro", migrated)
    logger.info("Inizializzazione database...")
    await init_db()
    if settings.privacy_anon:
        async with AsyncSessionLocal() as account_db:
            await ensure_anonymous_accounts(account_db)
            active_ids = (
                await account_db.scalars(
                    select(Job.document_id).where(
                        Job.status.in_(("queued", "running")),
                        Job.document_id.is_not(None),
                    )
                )
            ).all()
        # Dopo un arresto improvviso i grezzi dei job ripristinati devono
        # sopravvivere: gli altri sono orfani e vengono rimossi subito.
        preserve = {str(document_id) for document_id in active_ids}
        removed = await asyncio.to_thread(cleanup_staging, 0, preserve)
        if removed:
            logger.info("Rimossi %d file grezzi rimasti in staging", removed)
    # Il download dei modelli può richiedere diversi minuti: non blocchiamo l'API.
    models_task = asyncio.create_task(ensure_models())
    worker_task = asyncio.create_task(worker_loop())
    try:
        yield
    finally:
        worker_task.cancel()
        models_task.cancel()
        for task in (worker_task, models_task):
            with suppress(asyncio.CancelledError):
                await task
        await close_client()


app = FastAPI(
    title="DocuSense API",
    description="Analisi documenti e risposte basate su RAG con Ollama e pgvector.",
    version="2.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Preview-Format", "X-Request-ID"],
)
app.add_middleware(ObservabilityMiddleware)

for router in (
    auth.router,
    oauth.router,
    projects.router,
    documents.router,
    jobs.router,
    search.router,
    chat.router,
    intelligence.router,
    security.router,
    admin.router,
    audit.router,
    eval.router,
    rag_eval.router,
    engineering.router,
    observability.router,
):
    app.include_router(router, prefix="/api")


@app.get("/api/health", tags=["info"])
async def health() -> dict[str, str | bool]:
    return {"status": "ok", "ollama": await is_ready()}


@app.get("/api/config", tags=["info"])
async def public_config(db: AsyncSession = Depends(get_db)) -> dict[str, str | bool]:
    """Flag non sensibili usati dal frontend per adattare l'interfaccia.

    Un database momentaneamente irraggiungibile non deve bloccare la lettura
    dei flag: in modalità desktop il setup resta obbligatorio (fail closed).
    """
    try:
        users = await db.scalar(select(func.count()).select_from(User)) or 0
    except Exception:
        # DNS, driver e pool possono sollevare tipi diversi: questo flag è
        # solo informativo e in single-user resta fail closed.
        logger.warning("Conteggio utenti non disponibile per /api/config")
        users = 0
    return {
        "privacy_mode": "anon" if settings.privacy_anon else "off",
        "preview_enabled": settings.preview_enabled,
        "keep_original": settings.keep_original,
        "app_mode": settings.app_mode,
        "setup_required": setup_required(settings.app_mode, users),
    }


@app.get("/api/setup/status", tags=["info"])
async def public_setup_status(db: AsyncSession = Depends(get_db)) -> dict[str, object]:
    """Verifica dei servizi locali per la configurazione guidata."""
    return await setup_status(db)


class SPAStaticFiles(StaticFiles):
    """StaticFiles con fallback a index.html per i router lato client."""

    async def _fallback(self, path: str, scope: dict) -> object:
        candidates = [f"{path}.html", "index.html"] if path else ["index.html"]
        for candidate in candidates:
            try:
                response = await super().get_response(candidate, scope)
            except StarletteHTTPException:
                continue
            if getattr(response, "status_code", 200) != 404:
                response.status_code = 200
                return response
        raise StarletteHTTPException(status_code=404)

    async def get_response(self, path: str, scope: dict) -> object:
        try:
            response = await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code == 404 and not path.startswith("api/"):
                return await self._fallback(path, scope)
            raise
        # StaticFiles con html=True restituisce 404.html con status 404 invece
        # di sollevare: in quel caso proviamo la pagina esportata o index.html.
        if getattr(response, "status_code", 200) == 404 and not path.startswith("api/"):
            return await self._fallback(path, scope)
        return response


def mount_desktop(app: FastAPI, directory: str) -> bool:
    """Monta il frontend statico sullo stesso origin, se la cartella esiste."""
    path = Path(directory)
    if not directory or not path.is_dir():
        return False
    # Va dopo tutte le API: un mount su "/" altrimenti intercetterebbe /api/*.
    app.mount("/", SPAStaticFiles(directory=path, html=True), name="desktop")
    return True


if not mount_desktop(app, settings.desktop_static_dir):

    @app.get("/", tags=["info"])
    async def root() -> dict[str, str]:
        return {"name": "DocuSense API", "docs": "/docs"}
