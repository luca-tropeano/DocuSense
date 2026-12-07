import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import ORMModel


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=255)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class UserIdentityOut(ORMModel):
    id: uuid.UUID
    provider: str
    email: EmailStr
    created_at: datetime


class UserOut(ORMModel):
    id: uuid.UUID
    email: EmailStr
    full_name: str | None
    role: str
    is_active: bool
    created_at: datetime
    auth_provider: str = "local"
    has_password: bool = False
    linked_providers: list[str] = Field(default_factory=list)


class AdminUserOut(UserOut):
    identities: list[UserIdentityOut] = Field(default_factory=list)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class OAuthProviderOut(BaseModel):
    id: str
    name: str
    enabled: bool
    start_url: str


class PasswordChangeIn(BaseModel):
    current_password: str | None = None
    new_password: str = Field(min_length=8, max_length=128)
