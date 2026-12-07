import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class Citation(BaseModel):
    marker: int
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_filename: str
    location: str
    content: str
    score: float
    support_score: float = 0.0
    page_number: int | None = None


class ChatSessionIn(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    document_id: uuid.UUID | None = None
    tags: list[str] = Field(default_factory=list)


class ChatSessionOut(ORMModel):
    id: uuid.UUID
    title: str
    document_id: uuid.UUID | None = None
    tags: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    document_id: uuid.UUID | None = None
    tags: list[str] = Field(default_factory=list)
    project_id: uuid.UUID | None = None


class ChatMessageOut(ORMModel):
    id: uuid.UUID
    role: str
    content: str
    citations: list[Citation] = Field(default_factory=list)
    my_feedback: int | None = None
    created_at: datetime


class FeedbackIn(BaseModel):
    rating: Literal[-1, 1]
    comment: str | None = Field(default=None, max_length=2000)


class FeedbackOut(ORMModel):
    id: uuid.UUID
    message_id: uuid.UUID
    user_id: uuid.UUID
    rating: int
    comment: str | None
    created_at: datetime


class ChatForkIn(BaseModel):
    message_id: uuid.UUID
    title: str | None = Field(default=None, max_length=200)
