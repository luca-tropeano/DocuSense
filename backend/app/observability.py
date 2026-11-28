"""Osservabilità leggera: correlation ID, log JSON, contatori ed errori 5xx."""

import json
import logging
import time
import uuid
from collections import defaultdict
from contextvars import ContextVar
from datetime import datetime, timezone

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.config import settings
from app.database import AsyncSessionLocal
from app.models import ErrorEvent
from app.services.privacy import (
    SanitizationError,
    safe_log_value,
    sanitize_or_raise,
)

logger = logging.getLogger("docusense.observability")

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")
_counters: dict[str, int] = defaultdict(int)
_started_at = time.time()


def current_request_id() -> str:
    return request_id_var.get()


def metrics_snapshot() -> dict:
    return {
        "uptime_seconds": round(time.time() - _started_at, 1),
        "counters": dict(_counters),
    }


async def _record_error(request: Request, request_id: str, exc: Exception) -> None:
    """Persiste solo metadati tecnici: mai body, token o testo dei documenti."""
    message = str(exc)[:500] or "Errore senza messaggio"
    if settings.privacy_anon:
        try:
            message = sanitize_or_raise(message)
        except SanitizationError:
            message = "Errore interno (dettagli non disponibili in modalità anonima)"
    try:
        async with AsyncSessionLocal() as db:
            db.add(
                ErrorEvent(
                    request_id=request_id,
                    method=request.method,
                    path=safe_log_value(request.url.path)[:512],
                    status_code=500,
                    error_type=type(exc).__name__[:120],
                    message=message,
                )
            )
            await db.commit()
    except Exception:  # noqa: BLE001 - l'osservabilità non deve rompere la risposta
        if settings.privacy_anon:
            logger.error("Impossibile registrare l'evento di errore")
        else:
            logger.exception("Impossibile registrare l'evento di errore")


class ObservabilityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        # In anon il correlation ID non può provenire dal client: finirebbe nei log.
        request_id = (
            uuid.uuid4().hex
            if settings.privacy_anon
            else (request.headers.get("X-Request-ID") or uuid.uuid4().hex)
        )
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        status = 500
        response: Response | None = None
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Request-ID"] = request_id
            return response
        except Exception as exc:
            await _record_error(request, request_id, exc)
            raise
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            _counters["requests"] += 1
            if status >= 500:
                _counters["errors"] += 1
            logger.info(
                json.dumps(
                    {
                        "event": "http_request",
                        "request_id": request_id,
                        "method": request.method,
                        "path": safe_log_value(request.url.path),
                        "status": status,
                        "duration_ms": duration_ms,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    },
                    ensure_ascii=False,
                )
            )
            request_id_var.reset(token)
