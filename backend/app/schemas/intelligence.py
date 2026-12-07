import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field


class SourceRef(BaseModel):
    document_id: uuid.UUID
    document_filename: str
    location: str
    content: str


class CompareIn(BaseModel):
    document_ids: list[uuid.UUID] = Field(min_length=2, max_length=4)
    question: str | None = Field(default=None, max_length=1000)


class CompareRow(BaseModel):
    aspect: str
    values: dict[str, str]
    sources: list[SourceRef] = Field(default_factory=list)


class CompareOut(BaseModel):
    summary: str
    rows: list[CompareRow]
    sources: list[SourceRef] = Field(default_factory=list)


class QuizIn(BaseModel):
    document_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    count: int = Field(default=8, ge=1, le=20)
    kind: Literal["mixed", "multiple", "open", "flashcard"] = "mixed"


class QuizItem(BaseModel):
    id: str
    type: Literal["multiple", "open", "flashcard"]
    question: str
    options: list[str] = Field(default_factory=list)
    answer: str
    explanation: str = ""
    source: SourceRef | None = None


class QuizOut(BaseModel):
    items: list[QuizItem]


class QuizCheckIn(BaseModel):
    question: str
    expected_answer: str
    user_answer: str
    source: SourceRef | None = None


class QuizCheckOut(BaseModel):
    correct: bool
    feedback: str
    source: SourceRef | None = None


class ExtractIn(BaseModel):
    document_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    schema_hint: str = Field(
        default="Estrai requisiti tecnici, date e valori numerici."
    )


class ExtractOut(BaseModel):
    data: dict[str, Any]
    csv: str
    sources: list[SourceRef] = Field(default_factory=list)


class ExcelAnalysisIn(BaseModel):
    document_id: uuid.UUID
    question: str = Field(min_length=1, max_length=1000)


class ExcelAnalysisOut(BaseModel):
    answer: str
    details: dict[str, Any] = Field(default_factory=dict)
    sources: list[SourceRef] = Field(default_factory=list)
