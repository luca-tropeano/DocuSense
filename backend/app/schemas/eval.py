import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class EvalEventOut(ORMModel):
    id: uuid.UUID
    question: str
    answer: str
    retrieved_count: int
    citation_count: int
    support_score: float
    is_no_answer: bool
    used_stream: bool
    feedback_rating: int | None = None
    created_at: datetime


class EvalMetricsOut(BaseModel):
    total: int
    with_citations: int
    citation_rate: float
    no_answer_rate: float
    avg_support_score: float
    avg_answer_length: float
    avg_feedback: float | None = None
    by_day: list[dict[str, Any]]


class EvalCaseIn(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    expected_answer: str | None = Field(default=None, max_length=2000)
    expected_chunk_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    document_id: uuid.UUID | None = None
    is_unanswerable: bool = False
    group_name: str = Field(default="generale", min_length=1, max_length=80)


class EvalCaseOut(ORMModel):
    id: uuid.UUID
    owner_id: uuid.UUID
    document_id: uuid.UUID | None
    question: str
    expected_answer: str | None
    expected_chunk_ids: list[str] = Field(default_factory=list)
    is_unanswerable: bool
    group_name: str
    created_at: datetime


class EvalGenerateIn(BaseModel):
    document_id: uuid.UUID
    count: int = Field(default=20, ge=1, le=100)
    group_name: str = Field(default="generale", min_length=1, max_length=80)


class EvalRunIn(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    mode: Literal["vector", "hybrid", "rerank"] = "hybrid"
    rerank: bool | None = None
    top_k: int = Field(default=5, ge=1, le=20)
    group_name: str | None = Field(default=None, max_length=80)


class EvalRunOut(ORMModel):
    id: uuid.UUID
    label: str
    status: str
    config: dict[str, Any] = Field(default_factory=dict)
    metrics: dict[str, Any] = Field(default_factory=dict)
    case_count: int
    cases: list[dict[str, Any]] = Field(default_factory=list)
    error: str | None = None
    created_at: datetime
    finished_at: datetime | None = None


class EvalCompareOut(BaseModel):
    baseline: EvalRunOut
    candidate: EvalRunOut
    deltas: dict[str, float]
    metric_labels: dict[str, str]
