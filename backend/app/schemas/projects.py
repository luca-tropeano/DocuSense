import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import ORMModel


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)


class ProjectOut(ORMModel):
    id: uuid.UUID
    name: str
    description: str | None
    owner_id: uuid.UUID
    created_at: datetime
    document_count: int = 0
    member_count: int = 0
    is_owner: bool = False


class ProjectMemberIn(BaseModel):
    email: EmailStr
    role: Literal["member", "admin"] = "member"


class ProjectMemberOut(ORMModel):
    user_id: uuid.UUID
    email: EmailStr
    full_name: str | None
    role: str
    created_at: datetime
