"""Endpoint OAuth/SSO: avvio flusso, callback e provider disponibili."""

from __future__ import annotations

import logging
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models import User, UserIdentity
from app.schemas import OAuthProviderOut
from app.security import create_access_token
from app.services.accounts import account_email, account_full_name, account_subject
from app.services.privacy import safe_log_value
from app.services.setup import registration_allowed
from app.services.oauth import (
    OAuthError,
    authorization_url,
    exchange_code,
    fetch_identity,
    get_provider,
    make_state,
    new_pkce,
    provider_labels,
    read_state,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth/oauth", tags=["autenticazione SSO"])

STATE_COOKIE = "documentsense_oauth_state"
COOKIE_PATH = "/api/auth/oauth"


def _callback_redirect(token: str | None = None, error: str | None = None) -> RedirectResponse:
    params = {"token": token} if token else {"error": error or "Accesso SSO non riuscito"}
    base = settings.frontend_url.rstrip("/")
    return RedirectResponse(
        f"{base}/auth/callback#{urlencode(params)}", status_code=status.HTTP_303_SEE_OTHER
    )


def _base_url() -> str:
    return settings.oauth_redirect_base_url.rstrip("/")


@router.get("/providers", response_model=list[OAuthProviderOut])
async def providers() -> list[OAuthProviderOut]:
    """Elenca i provider SSO configurati (senza esporre segreti)."""
    result: list[OAuthProviderOut] = []
    for provider_id, name in provider_labels().items():
        provider = await get_provider(provider_id)
        result.append(
            OAuthProviderOut(
                id=provider_id,
                name=name,
                enabled=provider is not None,
                start_url=f"{_base_url()}/api/auth/oauth/{provider_id}/start",
            )
        )
    return result


@router.get("/{provider_id}/start")
async def start(provider_id: str) -> RedirectResponse:
    provider = await get_provider(provider_id)
    if provider is None:
        raise HTTPException(status_code=400, detail="Provider SSO non configurato")

    verifier, challenge, nonce = new_pkce()
    state = make_state(provider.id, verifier, nonce)
    response = RedirectResponse(
        authorization_url(provider, state, challenge, nonce),
        status_code=status.HTTP_303_SEE_OTHER,
    )
    response.set_cookie(
        STATE_COOKIE,
        state,
        max_age=settings.oauth_state_ttl_seconds,
        path=COOKIE_PATH,
        httponly=True,
        secure=_base_url().startswith("https://"),
        samesite="lax",
    )
    return response


async def _resolve_user(db: AsyncSession, identity) -> User:
    """Collega un'identità SSO a un utente esistente o ne crea uno nuovo."""
    subject = account_subject(identity.subject)
    email = account_email(identity.email)
    linked = await db.scalar(
        select(UserIdentity).where(
            UserIdentity.provider == identity.provider,
            UserIdentity.subject == subject,
        )
    )
    if linked is not None:
        user = await db.get(User, linked.user_id)
        if user is None or not user.is_active:
            raise OAuthError("Account non attivo")
        linked.email = email
        user.auth_provider = identity.provider
        await db.commit()
        return user

    user = await db.scalar(select(User).where(User.email == email))
    if user is not None and not user.is_active:
        raise OAuthError("Account disattivato: contatta un amministratore")

    is_first = False
    if user is None:
        total = await db.scalar(select(func.count()).select_from(User)) or 0
        if not registration_allowed(settings.app_mode, total):
            raise OAuthError(
                "Registrazione disabilitata: esiste già un account proprietario"
            )
        is_first = total == 0
        user = User(
            email=email,
            hashed_password=None,
            full_name=account_full_name(identity.full_name),
            role="admin" if is_first else "user",
            is_active=True,
            auth_provider=identity.provider,
        )
        db.add(user)
        await db.flush()

    db.add(
        UserIdentity(
            user_id=user.id,
            provider=identity.provider,
            subject=subject,
            email=email,
        )
    )
    user.auth_provider = identity.provider
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        # Un altro flusso ha già collegato la stessa identità: la usiamo.
        linked = await db.scalar(
            select(UserIdentity).where(
                UserIdentity.provider == identity.provider,
                UserIdentity.subject == subject,
            )
        )
        if linked is None:
            raise OAuthError("Collegamento dell'account non riuscito") from None
        user = await db.get(User, linked.user_id)
        if user is None or not user.is_active:
            raise OAuthError("Account non attivo")
        return user
    await db.refresh(user)
    return user


@router.get("/{provider_id}/callback")
async def callback(
    provider_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> RedirectResponse:
    if request.query_params.get("error"):
        return _callback_redirect(error="Accesso SSO annullato o rifiutato")

    code = request.query_params.get("code")
    state = request.query_params.get("state")
    if not code or not state:
        return _callback_redirect(error="Parametri OAuth mancanti")

    try:
        payload = read_state(state, request.cookies.get(STATE_COOKIE), provider_id)
        provider = await get_provider(provider_id)
        if provider is None:
            raise OAuthError("Provider SSO non configurato")
        access_token = await exchange_code(provider, code, str(payload["cv"]))
        identity = await fetch_identity(provider, access_token)
        user = await _resolve_user(db, identity)
    except OAuthError as exc:
        await db.rollback()
        if settings.privacy_anon:
            logger.warning(
                "OAuth callback fallito (%s)", safe_log_value(provider_id)
            )
            error_message = "Accesso SSO non riuscito"
        else:
            logger.warning("OAuth callback fallito (%s): %s", provider_id, exc)
            error_message = str(exc)
        response = _callback_redirect(error=error_message)
        response.delete_cookie(STATE_COOKIE, path=COOKIE_PATH)
        return response
    except Exception:
        await db.rollback()
        if settings.privacy_anon:
            logger.error(
                "Errore imprevisto nel callback OAuth (%s)",
                safe_log_value(provider_id),
            )
        else:
            logger.exception("Errore imprevisto nel callback OAuth (%s)", provider_id)
        response = _callback_redirect(error="Accesso SSO non riuscito")
        response.delete_cookie(STATE_COOKIE, path=COOKIE_PATH)
        return response

    response = _callback_redirect(token=create_access_token(str(user.id)))
    response.delete_cookie(STATE_COOKIE, path=COOKIE_PATH)
    return response
