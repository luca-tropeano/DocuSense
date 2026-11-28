"""Politiche e diagnostica della prima configurazione desktop.

Il ruolo admin resta nel backend: qui si decide solo se l'interfaccia deve
proporre la creazione del proprietario e se sono ammesse nuove registrazioni.
Gli stati esposti al frontend sono volutamente generici: non rivelano percorsi,
host, chiavi o messaggi di errore dei servizi.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.services.ollama import get_client

MIN_FREE_GB = 2.0


def setup_required(app_mode: str, user_count: int) -> bool:
    """Vero quando manca ancora l'account proprietario in modalità desktop."""
    return app_mode == "single_user" and user_count == 0


def registration_allowed(app_mode: str, user_count: int) -> bool:
    """In single-user si può creare solo il primo account, non gli altri."""
    return app_mode != "single_user" or user_count == 0


async def check_database(db: AsyncSession) -> bool:
    """Verifica che PostgreSQL risponda, senza esporre dettagli di connessione."""
    try:
        await db.scalar(text("SELECT 1"))
        return True
    except Exception:
        # Un errore di rete o del driver viene riportato come database non
        # pronto, senza esporre dettagli della connessione al frontend.
        return False


async def check_ollama() -> dict[str, object]:
    """Stato generico di Ollama e dei modelli richiesti dall'applicazione."""
    required = (settings.ollama_llm_model, settings.ollama_embed_model)
    try:
        response = await get_client().get("/api/tags", timeout=5.0)
        response.raise_for_status()
        payload = response.json()
        available = {
            item.get("name", "").split(":")[0] for item in payload.get("models", [])
        }
    except (httpx.HTTPError, ValueError, AttributeError, TypeError):
        return {"reachable": False, "models_ready": False, "missing_models": []}
    missing = [model for model in required if model.split(":")[0] not in available]
    return {
        "reachable": True,
        "models_ready": not missing,
        "missing_models": missing,
    }


def check_disk() -> tuple[bool, float]:
    """Spazio libero in GB sul volume usato dall'applicazione."""
    upload_dir = Path(settings.upload_dir)
    for candidate in (upload_dir, upload_dir.parent, Path.cwd()):
        try:
            free_gb = round(shutil.disk_usage(candidate).free / (1024**3), 1)
        except OSError:
            continue
        return free_gb >= MIN_FREE_GB, free_gb
    return False, 0.0


async def setup_status(db: AsyncSession) -> dict[str, object]:
    """Stati essenziali per la configurazione guidata del proprietario."""
    database = await check_database(db)
    ollama = await check_ollama()
    disk_ok, free_gb = check_disk()
    model_ok = bool(ollama["models_ready"])
    reachable = bool(ollama["reachable"])
    return {
        "database": database,
        "ollama": reachable,
        "models_ready": model_ok,
        "missing_models": ollama["missing_models"],
        "disk_ok": disk_ok,
        "free_gb": free_gb,
        "ready": database and reachable and model_ok and disk_ok,
    }
