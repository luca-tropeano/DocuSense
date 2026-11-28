"""Identificativi di account opachi quando la modalità anonima è attiva.

L'email viene usata come chiave di accesso, quindi non può essere sostituita da
un token process-locale: l'HMAC con `JWT_SECRET` è stabile tra riavvi ma non
consente di ricostruire l'email. Ruotando `JWT_SECRET` gli account anonimi
vanno ricreati: è una conseguenza voluta della modalità anonima.
"""

from __future__ import annotations

import hashlib
import hmac

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import User, UserIdentity


def opaque_identifier(value: str, namespace: str) -> str:
    digest = hmac.new(
        settings.jwt_secret.encode("utf-8"),
        f"{namespace}:{value}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"anon-{digest[:32]}"


def account_email(value: str | None) -> str:
    normalized = str(value or "").lower().strip()
    if not settings.privacy_anon:
        return normalized
    return opaque_identifier(normalized, "email")


def account_subject(value: str) -> str:
    if not settings.privacy_anon:
        return value
    return opaque_identifier(value, "subject")


def account_full_name(value: str | None) -> str | None:
    if not settings.privacy_anon:
        return value
    # Nome e cognome sono identificativi: in anon non vengono memorizzati.
    return None


async def ensure_anonymous_accounts(db: AsyncSession) -> None:
    """Fail closed se il database contiene ancora account identificabili."""
    if not settings.privacy_anon:
        return
    if settings.jwt_secret == "cambia-questa-chiave-in-produzione":
        raise RuntimeError(
            "PRIVACY_MODE=anon richiede un JWT_SECRET dedicato e non predefinito"
        )
    legacy_users = await db.scalar(
        select(User).where(User.email.like("%@%")).limit(1)
    )
    if legacy_users is not None:
        raise RuntimeError(
            "PRIVACY_MODE=anon richiede un database nuovo: "
            "sono presenti account con email identificabile"
        )
    legacy_identities = await db.scalar(
        select(UserIdentity)
        .where(
            UserIdentity.email.like("%@%")
            | ~UserIdentity.subject.startswith("anon-")
        )
        .limit(1)
    )
    if legacy_identities is not None:
        raise RuntimeError(
            "PRIVACY_MODE=anon richiede un database nuovo: "
            "sono presenti identità SSO identificabili"
        )
    legacy_names = await db.scalar(
        select(User)
        .where(User.full_name.is_not(None), User.full_name != "")
        .limit(1)
    )
    if legacy_names is not None:
        raise RuntimeError(
            "PRIVACY_MODE=anon richiede un database nuovo: "
            "sono presenti nominativi identificabili"
        )
