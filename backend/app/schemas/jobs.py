import uuid
from datetime import datetime

from app.schemas.common import ORMModel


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
