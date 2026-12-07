import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class SearchIn(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    limit: int = Field(default=6, ge=1, le=20)
    document_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    file_type: str | None = Field(default=None, max_length=10)
    tags: list[str] = Field(default_factory=list)
    date_from: date | None = None
    date_to: date | None = None
    include_summary: bool = True
    mode: Literal["vector", "hybrid", "rerank"] = "vector"


class SearchFacetsOut(BaseModel):
    by_tag: dict[str, int]
    by_project: dict[str, int]
    by_file_type: dict[str, int]


class SearchResult(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_filename: str
    project_id: uuid.UUID | None = None
    project_name: str | None = None
    summary: str | None = None
    tags: list[str] = Field(default_factory=list)
    content: str
    score: float
    vector_score: float | None = None
    text_score: float | None = None
    page_number: int | None
    sheet_name: str | None
    paragraph_index: int | None
    row_number: int | None
    location: str


class SavedSearchIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    query: str = Field(min_length=1, max_length=1000)
    filters: dict[str, Any] = Field(default_factory=dict)


class SavedSearchOut(ORMModel):
    id: uuid.UUID
    owner_id: uuid.UUID
    name: str
    query: str
    filters: dict[str, Any]
    created_at: datetime
