from typing import Literal

from pydantic import BaseModel, EmailStr, Field


class AdminUserUpdate(BaseModel):
    role: Literal["user", "admin"] | None = None
    is_active: bool | None = None
    full_name: str | None = Field(default=None, max_length=255)


class AdminUserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=255)
    role: Literal["user", "admin"] = "user"


class AdminStatsOut(BaseModel):
    users: int
    documents: int
    chunks: int
    by_status: dict[str, int]
    by_type: dict[str, int]
