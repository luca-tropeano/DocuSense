import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class ObservabilityMetricsOut(BaseModel):
    uptime_seconds: float
    counters: dict[str, int]
    request_id: str


class ErrorEventOut(ORMModel):
    id: uuid.UUID
    request_id: str
    method: str
    path: str
    status_code: int
    error_type: str
    message: str
    created_at: datetime


class BenchmarkIn(BaseModel):
    query: str = Field(min_length=3, max_length=500)
    mode: Literal["vector", "hybrid", "rerank"] = "hybrid"
    top_k: int = Field(default=5, ge=1, le=20)
    repeats: int = Field(default=1, ge=1, le=5)


class BenchmarkOut(BaseModel):
    query: str
    mode: str
    repeats: int
    runs: list[dict[str, Any]]
    averages_ms: dict[str, float]


class InjectionScanIn(BaseModel):
    text: str = Field(min_length=1, max_length=10000)


class InjectionScanOut(BaseModel):
    patterns: list[str]
    sanitized_preview: str


class InjectionSuiteOut(BaseModel):
    total: int
    passed: int
    results: list[dict[str, Any]]
