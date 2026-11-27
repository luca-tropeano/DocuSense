"""Protocollo OAuth 2.0 / OpenID Connect per Google, GitHub e provider OIDC generici."""

from __future__ import annotations

import base64
import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
import jwt

from app.config import settings


class OAuthError(Exception):
    """Errore durante il flusso OAuth/SSO."""


@dataclass(frozen=True)
class OAuthIdentity:
    provider: str
    subject: str
    email: str
    email_verified: bool
    full_name: str | None


@dataclass(frozen=True)
class OAuthProvider:
    id: str
    name: str
    client_id: str
    client_secret: str
    authorization_url: str
    token_url: str
    userinfo_url: str
    scopes: str
    emails_url: str | None = None

    @property
    def enabled(self) -> bool:
        if not self.authorization_url or not self.token_url or not self.userinfo_url:
            return False
        if self.id == "oidc":
            return bool(self.client_id)
        return bool(self.client_id and self.client_secret)


_oidc_cache: dict[str, tuple[str, str, str]] = {}


def provider_labels() -> dict[str, str]:
    return {"google": "Google", "github": "GitHub", "oidc": settings.oidc_name}


def _provider_names() -> dict[str, str]:
    return provider_labels()


async def _discover_oidc() -> tuple[str, str, str]:
    issuer = settings.oidc_issuer.strip().rstrip("/")
    if not issuer:
        raise OAuthError("OIDC_ISSUER non configurato")
    if issuer in _oidc_cache:
        return _oidc_cache[issuer]

    url = f"{issuer}/.well-known/openid-configuration"
    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            response = await client.get(url)
            response.raise_for_status()
            metadata = response.json()
        endpoints = (
            str(metadata.get("authorization_endpoint") or ""),
            str(metadata.get("token_endpoint") or ""),
            str(metadata.get("userinfo_endpoint") or ""),
        )
    except (httpx.HTTPError, ValueError) as exc:
        raise OAuthError("Scoperta OIDC non riuscita") from exc

    if not all(endpoints):
        raise OAuthError("Documento di scoperta OIDC incompleto")
    _oidc_cache[issuer] = endpoints
    return endpoints


async def get_provider(provider_id: str) -> OAuthProvider | None:
    """Restituisce un provider configurato oppure None se non è abilitato."""
    provider_id = provider_id.lower()
    name = _provider_names().get(provider_id)
    if not name:
        return None

    if provider_id == "google":
        provider = OAuthProvider(
            id="google",
            name=name,
            client_id=settings.google_client_id,
            client_secret=settings.google_client_secret,
            authorization_url="https://accounts.google.com/o/oauth2/v2/auth",
            token_url="https://oauth2.googleapis.com/token",
            userinfo_url="https://openidconnect.googleapis.com/v1/userinfo",
            scopes="openid email profile",
        )
    elif provider_id == "github":
        provider = OAuthProvider(
            id="github",
            name=name,
            client_id=settings.github_client_id,
            client_secret=settings.github_client_secret,
            authorization_url="https://github.com/login/oauth/authorize",
            token_url="https://github.com/login/oauth/access_token",
            userinfo_url="https://api.github.com/user",
            emails_url="https://api.github.com/user/emails",
            scopes="read:user user:email",
        )
    else:
        authorization = settings.oidc_authorization_url.strip()
        token = settings.oidc_token_url.strip()
        userinfo = settings.oidc_userinfo_url.strip()
        if not (authorization and token and userinfo):
            try:
                authorization, token, userinfo = await _discover_oidc()
            except OAuthError:
                return None
        provider = OAuthProvider(
            id="oidc",
            name=name,
            client_id=settings.oidc_client_id,
            client_secret=settings.oidc_client_secret,
            authorization_url=authorization,
            token_url=token,
            userinfo_url=userinfo,
            scopes=settings.oidc_scopes.strip() or "openid email profile",
        )

    return provider if provider.enabled else None


def new_pkce() -> tuple[str, str, str]:
    """Restituisce (code_verifier, code_challenge, nonce)."""
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("utf-8")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge, secrets.token_urlsafe(24)


def make_state(provider_id: str, verifier: str, nonce: str) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "p": provider_id,
            "cv": verifier,
            "n": nonce,
            "iat": now,
            "exp": now + timedelta(seconds=settings.oauth_state_ttl_seconds),
        },
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )


def read_state(state: str, cookie_state: str | None, provider_id: str) -> dict:
    if not cookie_state or not secrets.compare_digest(state, cookie_state):
        raise OAuthError("Richiesta OAuth non valida: stato mancante o diverso")
    try:
        payload = jwt.decode(
            state, settings.jwt_secret, algorithms=[settings.jwt_algorithm]
        )
    except jwt.PyJWTError as exc:
        raise OAuthError("Stato OAuth scaduto o non valido") from exc
    if payload.get("p") != provider_id or not payload.get("cv"):
        raise OAuthError("Stato OAuth non coerente con il provider")
    return payload


def redirect_uri(provider_id: str) -> str:
    base = settings.oauth_redirect_base_url.rstrip("/")
    return f"{base}/api/auth/oauth/{provider_id}/callback"


def authorization_url(
    provider: OAuthProvider, state: str, challenge: str, nonce: str
) -> str:
    params: dict[str, str] = {
        "client_id": provider.client_id,
        "redirect_uri": redirect_uri(provider.id),
        "response_type": "code",
        "scope": provider.scopes,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    if provider.id != "github":
        params["nonce"] = nonce
    if provider.id == "google":
        params["prompt"] = "select_account"
    separator = "&" if "?" in provider.authorization_url else "?"
    return f"{provider.authorization_url}{separator}{urlencode(params)}"


async def exchange_code(
    provider: OAuthProvider, code: str, verifier: str
) -> str:
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri(provider.id),
        "client_id": provider.client_id,
        "code_verifier": verifier,
    }
    if provider.client_secret:
        data["client_secret"] = provider.client_secret
    headers = {"Accept": "application/json"}
    try:
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            response = await client.post(provider.token_url, data=data, headers=headers)
    except httpx.HTTPError as exc:
        raise OAuthError("Impossibile contattare il provider OAuth") from exc
    if response.status_code >= 400:
        raise OAuthError(f"Scambio del codice non riuscito ({response.status_code})")
    try:
        token = response.json().get("access_token")
    except ValueError as exc:
        raise OAuthError("Risposta del provider non valida") from exc
    if not token:
        raise OAuthError("Il provider non ha restituito un token di accesso")
    return str(token)


async def _get_json(client: httpx.AsyncClient, url: str, token: str) -> dict:
    try:
        response = await client.get(
            url,
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        )
    except httpx.HTTPError as exc:
        raise OAuthError("Impossibile leggere il profilo dal provider") from exc
    if response.status_code >= 400:
        raise OAuthError(f"Profilo non disponibile ({response.status_code})")
    try:
        payload = response.json()
    except ValueError as exc:
        raise OAuthError("Profilo del provider non valido") from exc
    if not isinstance(payload, dict):
        raise OAuthError("Profilo del provider non valido")
    return payload


async def fetch_identity(provider: OAuthProvider, token: str) -> OAuthIdentity:
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        if provider.id == "github":
            profile = await _get_json(client, provider.userinfo_url, token)
            emails_payload = (
                await _get_json(client, provider.emails_url, token)
                if provider.emails_url
                else []
            )
            emails = emails_payload if isinstance(emails_payload, list) else []
            chosen = next(
                (item for item in emails if item.get("primary") and item.get("verified")),
                None,
            ) or next((item for item in emails if item.get("verified")), None)
            subject = str(profile.get("id") or "")
            email = chosen.get("email") if chosen else profile.get("email")
            verified = bool(chosen)
            name = profile.get("name") or profile.get("login")
        else:
            profile = await _get_json(client, provider.userinfo_url, token)
            subject = str(profile.get("sub") or profile.get("id") or "")
            email = profile.get("email")
            verified = profile.get("email_verified", False)
            if isinstance(verified, str):
                verified = verified.lower() == "true"
            name = profile.get("name") or profile.get("preferred_username")

    if not subject or not email:
        raise OAuthError("Il provider non ha restituito email e identificativo")
    email = str(email).lower().strip()
    if settings.oauth_require_verified_email and not verified:
        raise OAuthError("Email non verificata dal provider")

    return OAuthIdentity(
        provider=provider.id,
        subject=subject,
        email=email,
        email_verified=bool(verified),
        full_name=str(name)[:255] if name else None,
    )
