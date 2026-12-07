import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import ORMModel


class DocumentOut(ORMModel):
    id: uuid.UUID
    filename: str
    file_type: str
    size_bytes: int
    status: str
    error: str | None
    page_count: int
    chunk_count: int = 0
    project_id: uuid.UUID | None = None
    project_name: str | None = None
    version: int = 1
    is_current: bool = True
    used_ocr: bool = False
    security_reviewed: bool = False
    finding_count: int = 0
    summary: str | None = None
    summary_focus: str | None = None
    tags: list[str] = Field(default_factory=list)
    job_id: uuid.UUID | None = None
    created_at: datetime
    processed_at: datetime | None


class RenameIn(BaseModel):
    filename: str = Field(min_length=1, max_length=512)


class SecurityFindingOut(ORMModel):
    id: uuid.UUID
    document_id: uuid.UUID
    document_filename: str | None = None
    kind: str
    severity: str
    location: str
    snippet: str
    created_at: datetime


class AclEntryIn(BaseModel):
    email: EmailStr
    permission: Literal["read", "write"] = "read"


class AclEntryOut(ORMModel):
    id: uuid.UUID
    document_id: uuid.UUID
    user_id: uuid.UUID
    email: EmailStr
    full_name: str | None = None
    permission: str
    created_at: datetime


class PermissionOut(ORMModel):
    document_id: uuid.UUID
    user_id: uuid.UUID
    email: str
    full_name: str | None
    permission: Literal["read", "write"]
    created_at: datetime


class PermissionIn(BaseModel):
    user_id: uuid.UUID
    permission: Literal["read", "write"] = "read"


class SummaryIn(BaseModel):
    focus: str = Field(min_length=3, max_length=500)


class PreviewChunkOut(BaseModel):
    content: str
    location: str
    page_number: int | None
    sheet_name: str | None
    paragraph_index: int | None
    row_number: int | None


class DocumentPreviewOut(BaseModel):
    document_id: uuid.UUID
    filename: str
    file_type: str
    page_count: int
    summary: str | None
    summary_focus: str | None
    tags: list[str]
    chunks: list[PreviewChunkOut]
