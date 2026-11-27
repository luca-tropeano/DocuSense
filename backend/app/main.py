import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import init_db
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
from app.services.jobs import worker_loop
from app.services.ollama import close_client, ensure_models, is_ready

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Inizializzazione database...")
    await init_db()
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


@app.get("/", tags=["info"])
async def root() -> dict[str, str]:
    return {"name": "DocuSense API", "docs": "/docs"}


@app.get("/api/health", tags=["info"])
async def health() -> dict[str, str | bool]:
    return {"status": "ok", "ollama": await is_ready()}
