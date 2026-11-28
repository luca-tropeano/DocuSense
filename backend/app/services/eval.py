"""Registrazione e aggregazione delle metriche di qualità RAG."""

import uuid

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import RagEvaluation, User
from app.services.privacy import safe_audit_details, sanitize_or_raise
from app.schemas import Citation, EvalMetricsOut


def record_evaluation(
    db: AsyncSession,
    user: User,
    question: str,
    answer: str,
    citations: list[Citation],
    retrieved_count: int,
    *,
    used_stream: bool = False,
    message_id: uuid.UUID | None = None,
    extra: dict | None = None,
) -> RagEvaluation:
    """Aggiunge una valutazione alla sessione corrente (commit a carico del chiamante)."""
    if settings.privacy_anon:
        # Fail closed: se la sanificazione non riesce non viene salvato nulla.
        question = sanitize_or_raise(question)
        answer = sanitize_or_raise(answer)
        extra = safe_audit_details(extra or {})
    entry = RagEvaluation(
        user_id=user.id,
        question=question[:2000],
        answer=answer[:4000],
        retrieved_count=retrieved_count,
        citation_count=len(citations),
        support_score=round(
            sum(item.support_score for item in citations) / len(citations), 4
        )
        if citations
        else 0.0,
        is_no_answer=not citations,
        used_stream=used_stream,
        message_id=message_id,
        extra=extra,
    )
    db.add(entry)
    return entry


async def get_metrics(db: AsyncSession, user_id: uuid.UUID | None = None) -> EvalMetricsOut:
    base = select().where(RagEvaluation.user_id == user_id) if user_id is not None else select()
    row = (
        await db.execute(
            base.with_only_columns(
                func.count().label("total"),
                func.count(case((RagEvaluation.citation_count > 0, 1))).label("with_citations"),
                func.count(case((RagEvaluation.is_no_answer.is_(True), 1))).label("no_answer"),
                func.coalesce(func.avg(RagEvaluation.support_score), 0.0).label("avg_support"),
                func.coalesce(func.avg(func.length(RagEvaluation.answer)), 0.0).label("avg_length"),
                func.avg(RagEvaluation.feedback_rating).label("avg_feedback"),
            )
        )
    ).one()
    total = int(row.total or 0)

    day = func.date_trunc("day", RagEvaluation.created_at)
    daily_stmt = select(
        day.label("day"),
        func.count().label("total"),
        func.coalesce(func.avg(RagEvaluation.support_score), 0.0).label("support"),
    )
    if user_id is not None:
        daily_stmt = daily_stmt.where(RagEvaluation.user_id == user_id)
    daily_rows = (
        await db.execute(
            daily_stmt.group_by(day).order_by(day.desc()).limit(14)
        )
    ).all()
    by_day = [
        {
            "day": item.day.strftime("%Y-%m-%d") if item.day else "",
            "total": int(item.total),
            "support_score": round(float(item.support), 4),
        }
        for item in daily_rows
    ]

    return EvalMetricsOut(
        total=total,
        with_citations=int(row.with_citations or 0),
        citation_rate=round((row.with_citations or 0) / total, 4) if total else 0.0,
        no_answer_rate=round((row.no_answer or 0) / total, 4) if total else 0.0,
        avg_support_score=round(float(row.avg_support or 0.0), 4),
        avg_answer_length=round(float(row.avg_length or 0.0), 1),
        avg_feedback=round(float(row.avg_feedback), 3) if row.avg_feedback is not None else None,
        by_day=list(reversed(by_day)),
    )
