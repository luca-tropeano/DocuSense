"""Registro delle azioni rilevanti. Il commit resta a carico del chiamante."""

import uuid

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import AuditLog, User
from app.services.privacy import safe_audit_details


def _as_uuid(value: object | None) -> uuid.UUID | None:
    if isinstance(value, uuid.UUID):
        return value
    if isinstance(value, str):
        try:
            return uuid.UUID(value)
        except ValueError:
            return None
    return None


def record_audit(
    db: AsyncSession,
    user: User,
    action: str,
    *,
    target_type: str | None = None,
    target_id: object | None = None,
    detail: dict | None = None,
    request: Request | None = None,
) -> None:
    """Aggiunge un evento di audit alla sessione corrente."""
    # In anon l'email dell'attore è già opaca (vedi services/accounts.py) e
    # l'indirizzo IP non viene memorizzato.
    ip = (
        request.client.host
        if not settings.privacy_anon
        and request is not None
        and request.client
        else None
    )
    db.add(
        AuditLog(
            user_id=user.id,
            actor_email=user.email,
            action=action,
            target_type=target_type,
            target_id=_as_uuid(target_id),
            detail=safe_audit_details(detail or {}),
            ip_address=ip,
        )
    )
