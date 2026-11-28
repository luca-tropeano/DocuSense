from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.deps import get_current_user
from app.models import User, UserIdentity
from app.schemas import (
    LoginIn,
    MessageAck,
    PasswordChangeIn,
    RegisterIn,
    TokenOut,
    UserIdentityOut,
    UserOut,
)
from app.security import create_access_token, hash_password, verify_password
from app.services.accounts import account_email, account_full_name
from app.services.audit import record_audit
from app.services.setup import registration_allowed
from app.services.users import (
    identity_payloads,
    linked_providers,
    user_payload,
)

router = APIRouter(prefix="/auth", tags=["autenticazione"])


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterIn, request: Request, db: AsyncSession = Depends(get_db)
) -> UserOut:
    email = account_email(payload.email)
    existing = await db.scalar(select(User).where(User.email == email))
    if existing:
        detail = (
            "Questa email è associata a un accesso SSO: usa il provider collegato"
            if not existing.hashed_password
            else "Questa email è già registrata"
        )
        raise HTTPException(status_code=400, detail=detail)

    total = await db.scalar(select(func.count()).select_from(User)) or 0
    if not registration_allowed(settings.app_mode, total):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Registrazione disabilitata: esiste già un account proprietario",
        )
    user = User(
        email=email,
        hashed_password=hash_password(payload.password),
        full_name=account_full_name(payload.full_name),
        role="admin" if total == 0 else "user",
        is_active=True,
        auth_provider="local",
    )
    db.add(user)
    await db.flush()
    record_audit(
        db,
        user,
        "auth.register",
        target_type="user",
        target_id=user.id,
        detail={"role": user.role},
        request=request,
    )
    await db.commit()
    await db.refresh(user)
    return UserOut.model_validate(user_payload(user))


@router.post("/login", response_model=TokenOut)
async def login(
    payload: LoginIn, request: Request, db: AsyncSession = Depends(get_db)
) -> TokenOut:
    email = account_email(payload.email)
    user = await db.scalar(select(User).where(User.email == email))
    if (
        user is None
        or not user.hashed_password
        or not verify_password(payload.password, user.hashed_password)
    ):
        raise HTTPException(status_code=401, detail="Email o password non corretti")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account disattivato")

    record_audit(
        db, user, "auth.login", target_type="user", target_id=user.id, request=request
    )
    await db.commit()

    return TokenOut(
        access_token=create_access_token(str(user.id)),
        token_type="bearer",
        user=UserOut.model_validate(
            user_payload(user, await linked_providers(db, user.id))
        ),
    )


@router.get("/me", response_model=UserOut)
async def me(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    return UserOut.model_validate(
        user_payload(current_user, await linked_providers(db, current_user.id))
    )


@router.post("/password", response_model=MessageAck)
async def change_password(
    payload: PasswordChangeIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageAck:
    """Imposta o aggiorna la password locale (utile per account creati via SSO)."""
    if current_user.hashed_password:
        if not payload.current_password or not verify_password(
            payload.current_password, current_user.hashed_password
        ):
            raise HTTPException(status_code=400, detail="Password attuale non corretta")
    current_user.hashed_password = hash_password(payload.new_password)
    await db.commit()
    return MessageAck(message="Password aggiornata")


@router.get("/identities", response_model=list[UserIdentityOut])
async def my_identities(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[UserIdentityOut]:
    return [
        UserIdentityOut.model_validate(item)
        for item in await identity_payloads(db, current_user.id)
    ]


@router.delete("/identities/{provider}", response_model=MessageAck)
async def unlink_identity(
    provider: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageAck:
    identity = await db.scalar(
        select(UserIdentity).where(
            UserIdentity.user_id == current_user.id, UserIdentity.provider == provider
        )
    )
    if identity is None:
        raise HTTPException(status_code=404, detail="Identità SSO non trovata")

    remaining = [
        item for item in await linked_providers(db, current_user.id) if item != provider
    ]
    if not current_user.hashed_password and not remaining:
        raise HTTPException(
            status_code=400,
            detail="Impossibile rimuovere l'unico metodo di accesso: imposta prima una password",
        )
    await db.delete(identity)
    if current_user.auth_provider == provider:
        current_user.auth_provider = remaining[0] if remaining else "local"
    await db.commit()
    return MessageAck(message="Identità SSO rimossa")
