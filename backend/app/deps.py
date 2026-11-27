import uuid

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import User
from app.security import decode_access_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

_credentials_error = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Credenziali non valide o scadute",
    headers={"WWW-Authenticate": "Bearer"},
)


async def _user_from_token(token: str, db: AsyncSession) -> User:
    subject = decode_access_token(token)
    if not subject:
        raise _credentials_error
    try:
        user_id = uuid.UUID(subject)
    except ValueError:
        raise _credentials_error from None

    user = await db.get(User, user_id)
    if user is None or not user.is_active:
        raise _credentials_error
    return user


async def get_current_user(
    token: str = Depends(oauth2_scheme), db: AsyncSession = Depends(get_db)
) -> User:
    return await _user_from_token(token, db)


async def get_current_user_from_query(
    request: Request, db: AsyncSession = Depends(get_db)
) -> User:
    """Autenticazione per risorse incorporate in iframe (anteprima PDF).

    L'iframe non può inviare l'header Authorization: accetta quindi anche il
    JWT come parametro `token`, oltre all'header Bearer standard.
    """
    token = request.query_params.get("token")
    if not token:
        authorization = request.headers.get("Authorization", "")
        if authorization.lower().startswith("bearer "):
            token = authorization[7:].strip()
    if not token:
        raise _credentials_error
    return await _user_from_token(token, db)


async def get_admin_user(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="È richiesto il ruolo di amministratore",
        )
    return current_user


async def get_optional_user_id(user: User = Depends(get_current_user)) -> tuple[uuid.UUID, bool]:
    """Restituisce (id utente, flag admin) per filtrare le risorse."""
    return user.id, user.role == "admin"
