"""Utility condivise per la serializzazione degli utenti."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User, UserIdentity


def user_payload(user: User, linked_providers: list[str] | None = None) -> dict[str, Any]:
    """Costruisce i dati pubblici di un utente, incluso lo stato SSO."""
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "is_active": user.is_active,
        "created_at": user.created_at,
        "auth_provider": user.auth_provider or "local",
        "has_password": bool(user.hashed_password),
        "linked_providers": linked_providers or [],
    }


async def linked_providers(db: AsyncSession, user_id) -> list[str]:
    result = await db.scalars(
        select(UserIdentity.provider).where(UserIdentity.user_id == user_id)
    )
    return list(result.all())


async def identity_payloads(db: AsyncSession, user_id) -> list[dict[str, Any]]:
    identities = (
        await db.scalars(
            select(UserIdentity)
            .where(UserIdentity.user_id == user_id)
            .order_by(UserIdentity.created_at)
        )
    ).all()
    return [
        {
            "id": item.id,
            "provider": item.provider,
            "email": item.email,
            "created_at": item.created_at,
        }
        for item in identities
    ]
