import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- Auth ----------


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


# ---------- Progetti ----------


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


# ---------- Documenti ----------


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


class MessageAck(BaseModel):
    message: str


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


# ---------- Ricerca ----------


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


# ---------- Chat ----------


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


# ---------- Intelligence ----------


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


# ---------- Admin ----------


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


# ---------- Permessi e audit ----------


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


class AuditEventOut(ORMModel):
    id: uuid.UUID
    user_id: uuid.UUID | None
    actor_email: str
    action: str
    target_type: str | None
    target_id: uuid.UUID | None
    detail: dict[str, Any] | None
    ip_address: str | None
    created_at: datetime


# ---------- Qualità RAG ----------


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


# ---------- Job, anteprima e riassunti mirati ----------


class JobOut(ORMModel):
    id: uuid.UUID
    kind: str
    status: str
    progress: int
    message: str
    document_id: uuid.UUID | None
    error: str | None
    cancel_requested: bool = False
    created_at: datetime
    finished_at: datetime | None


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


class EvalMetricsOut(BaseModel):
    total: int
    with_citations: int
    citation_rate: float
    no_answer_rate: float
    avg_support_score: float
    avg_answer_length: float
    avg_feedback: float | None = None
    by_day: list[dict[str, Any]]


# ---------- RAG regression testing ----------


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


# ---------- Engineering Edition: osservabilità, performance, ACL, fork ----------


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


class ChatForkIn(BaseModel):
    message_id: uuid.UUID
    title: str | None = Field(default=None, max_length=200)


class InjectionScanIn(BaseModel):
    text: str = Field(min_length=1, max_length=10000)


class InjectionScanOut(BaseModel):
    patterns: list[str]
    sanitized_preview: str


class InjectionSuiteOut(BaseModel):
    total: int
    passed: int
    results: list[dict[str, Any]]

