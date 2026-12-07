import uuid
from datetime import datetime
from typing import Any

from app.schemas.common import ORMModel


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
