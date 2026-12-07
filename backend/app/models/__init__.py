"""Modelli SQLAlchemy organizzati per dominio.

Il package re-esporta tutte le classi, così il resto dell'applicazione può
continuare a usare ``from app.models import ...`` senza conoscere la struttura
interna.
"""

from app.models.base import Base
from app.models.user import User, UserIdentity
from app.models.project import Project, ProjectMember
from app.models.document import Chunk, Document, DocumentAcl, SecurityFinding
from app.models.chat import AnswerFeedback, ChatMessage, ChatSession
from app.models.eval import EvalCase, EvalRun, RagEvaluation
from app.models.ops import AuditLog, ErrorEvent, Job, SavedSearch

__all__ = [
    "AnswerFeedback",
    "AuditLog",
    "Base",
    "ChatMessage",
    "ChatSession",
    "Chunk",
    "Document",
    "DocumentAcl",
    "ErrorEvent",
    "EvalCase",
    "EvalRun",
    "Job",
    "Project",
    "ProjectMember",
    "RagEvaluation",
    "SavedSearch",
    "SecurityFinding",
    "User",
    "UserIdentity",
]
