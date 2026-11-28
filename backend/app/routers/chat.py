import json
import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import AsyncSessionLocal, get_db
from app.deps import get_current_user
from app.models import AnswerFeedback, ChatMessage, ChatSession, RagEvaluation, User
from app.schemas import (
    ChatMessageOut,
    ChatSessionIn,
    ChatSessionOut,
    FeedbackIn,
    FeedbackOut,
    MessageAck,
    MessageIn,
)
from app.services.access import get_accessible_document
from app.services.audit import record_audit
from app.services.eval import record_evaluation
from app.services.ollama import OllamaError
from app.services.privacy import SanitizationError, sanitize_or_raise
from app.services.rag import (
    NO_ANSWER,
    answer,
    build_citations,
    retrieve,
    rewrite_query,
    stream_answer,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])


def _sse(event: str, data: dict) -> str:
    """Codifica un evento SSE con payload JSON."""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _safe_text(value: str | None) -> str | None:
    """Sanifica il testo utente prima di qualsiasi scrittura su DB."""
    if value is None:
        return None
    try:
        return sanitize_or_raise(value)
    except SanitizationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


def _safe_tags(tags: list[str] | None) -> list[str]:
    return [item for item in (_safe_text(tag) for tag in tags or []) if item]


def _chat_retrieval() -> tuple[str, bool]:
    """Modalità di ricerca della chat: hybrid pesato, senza rerank LLM di default."""
    mode = settings.rag_chat_mode
    if mode == "rerank":
        return "hybrid", True
    if mode not in {"vector", "hybrid"}:
        return "hybrid", False
    return mode, settings.rag_rerank_chat


async def _owned_session(
    db: AsyncSession, session_id: uuid.UUID, user: User
) -> ChatSession:
    session = await db.get(ChatSession, session_id)
    if session is None or session.user_id != user.id:
        raise HTTPException(status_code=404, detail="Chat non trovata")
    return session


async def _history(db: AsyncSession, session_id: uuid.UUID) -> list[dict[str, str]]:
    rows = (
        await db.scalars(
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.created_at.desc())
            .limit(6)
        )
    ).all()
    return [
        {"role": row.role, "content": row.content}
        for row in reversed(rows)
        if row.content.strip()
    ]


async def _resolve_scope(
    db: AsyncSession, session: ChatSession, payload: MessageIn, user: User
) -> tuple[uuid.UUID | None, list[str], uuid.UUID | None]:
    document_id = payload.document_id or session.document_id
    if document_id is not None:
        await get_accessible_document(db, document_id, user)
    tags = _safe_tags(payload.tags or session.tags or [])
    if payload.document_id is not None:
        session.document_id = document_id
    if payload.tags:
        session.tags = tags
    return document_id, tags, payload.project_id


@router.post(
    "/sessions", response_model=ChatSessionOut, status_code=201
)
async def create_session(
    payload: ChatSessionIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ChatSession:
    if payload.document_id is not None:
        await get_accessible_document(db, payload.document_id, current_user)
    session = ChatSession(
        user_id=current_user.id,
        title=_safe_text(payload.title) or "Nuova chat",
        document_id=payload.document_id,
        tags=_safe_tags(payload.tags),
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return session


@router.get("/sessions", response_model=list[ChatSessionOut])
async def list_sessions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ChatSession]:
    result = await db.scalars(
        select(ChatSession)
        .where(ChatSession.user_id == current_user.id)
        .order_by(ChatSession.updated_at.desc())
    )
    return list(result.all())


@router.delete("/sessions/{session_id}", response_model=MessageAck)
async def delete_session(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageAck:
    session = await _owned_session(db, session_id, current_user)
    await db.delete(session)
    await db.commit()
    return MessageAck(message="Chat eliminata")


@router.get(
    "/sessions/{session_id}/messages", response_model=list[ChatMessageOut]
)
async def list_messages(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ChatMessage]:
    await _owned_session(db, session_id, current_user)
    result = await db.scalars(
        select(ChatMessage)
        .where(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.asc())
    )
    messages = list(result.all())
    feedback_rows = (
        await db.scalars(
            select(AnswerFeedback).where(
                AnswerFeedback.user_id == current_user.id,
                AnswerFeedback.message_id.in_([message.id for message in messages]),
            )
        )
    ).all()
    feedback_by_message = {row.message_id: row.rating for row in feedback_rows}
    return [
        ChatMessageOut.model_validate(message).model_copy(
            update={"my_feedback": feedback_by_message.get(message.id)}
        )
        for message in messages
    ]


@router.post(
    "/sessions/{session_id}/messages", response_model=ChatMessageOut
)
async def send_message(
    session_id: uuid.UUID,
    payload: MessageIn,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ChatMessage:
    question = _safe_text(payload.content) or ""
    session = await _owned_session(db, session_id, current_user)
    history = await _history(db, session.id)
    document_id, tags, project_id = await _resolve_scope(
        db, session, payload, current_user
    )

    if session.title in {"Nuova chat", "Nuova conversazione"}:
        session.title = question[:60] + ("…" if len(question) > 60 else "")
    session.updated_at = datetime.now(timezone.utc)

    db.add(ChatMessage(session_id=session.id, role="user", content=question))
    record_audit(
        db,
        current_user,
        "chat.message",
        target_type="chat_session",
        target_id=session.id,
        detail={"stream": False, "document_id": str(document_id) if document_id else None},
        request=request,
    )
    await db.commit()

    try:
        query, used_llm = await rewrite_query(question, history)
        mode, rerank = _chat_retrieval()
        results = await retrieve(
            db,
            query,
            current_user.id,
            current_user.role == "admin",
            mode=mode,
            rerank=rerank,
            document_id=document_id,
            tags=tags,
            project_id=project_id,
        )
        content, citations = await answer(query, results)
    except OllamaError:
        query, used_llm, results = question, False, []
        content = "Il servizio di ricerca non è momentaneamente disponibile. Riprova tra poco."
        citations = []

    content = _safe_text(content) or NO_ANSWER
    safe_rewritten = _safe_text(query) or ""
    reply = ChatMessage(
        session_id=session.id,
        role="assistant",
        content=content,
        citations=[citation.model_dump(mode="json") for citation in citations],
    )
    db.add(reply)
    await db.commit()
    await db.refresh(reply)
    record_evaluation(
        db,
        current_user,
        question,
        content,
        citations,
        len(results),
        message_id=reply.id,
        extra={
            "rewritten_query": safe_rewritten,
            "query_rewritten_by_llm": used_llm,
            "history_turns": len(history),
            "document_id": str(document_id) if document_id else None,
            "tags": tags,
        },
    )
    await db.commit()
    return reply


@router.post("/sessions/{session_id}/messages/stream", response_model=None)
async def send_message_stream(
    session_id: uuid.UUID,
    payload: MessageIn,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Invia un messaggio e restituisce la risposta RAG in streaming (SSE)."""
    question = _safe_text(payload.content) or ""
    session = await _owned_session(db, session_id, current_user)
    history = await _history(db, session.id)
    document_id, tags, project_id = await _resolve_scope(
        db, session, payload, current_user
    )

    if session.title in {"Nuova chat", "Nuova conversazione"}:
        session.title = question[:60] + ("…" if len(question) > 60 else "")
    session.updated_at = datetime.now(timezone.utc)
    db.add(ChatMessage(session_id=session.id, role="user", content=question))
    record_audit(
        db,
        current_user,
        "chat.message",
        target_type="chat_session",
        target_id=session.id,
        detail={
            "stream": True,
            "document_id": str(document_id) if document_id else None,
        },
        request=request,
    )
    await db.commit()

    user_id = current_user.id
    is_admin = current_user.role == "admin"
    session_uuid = session.id

    async def events():
        async with AsyncSessionLocal() as stream_db:
            try:
                query, used_llm = await rewrite_query(question, history)
                mode, rerank = _chat_retrieval()
                results = await retrieve(
                    stream_db,
                    query,
                    user_id,
                    is_admin,
                    mode=mode,
                    rerank=rerank,
                    document_id=document_id,
                    tags=tags,
                    project_id=project_id,
                )
                collected: list[str] = []
                async for piece in stream_answer(query, results):
                    collected.append(piece)
                    # In anon il modello può ancora produrre identificativi a cavallo
                    # tra frammenti: si invia un solo delta dopo la sanificazione.
                    if not settings.privacy_anon:
                        yield _sse("delta", {"text": piece})

                content = _safe_text("".join(collected).strip()) or NO_ANSWER
                if settings.privacy_anon:
                    yield _sse("delta", {"text": content})
                citations = build_citations(content, results)
                if results and not citations and NO_ANSWER not in content:
                    content = NO_ANSWER
                    citations = []

                reply = ChatMessage(
                    session_id=session_uuid,
                    role="assistant",
                    content=content,
                    citations=[item.model_dump(mode="json") for item in citations],
                )
                stream_db.add(reply)
                await stream_db.commit()
                await stream_db.refresh(reply)
                stream_user = await stream_db.get(User, user_id)
                if stream_user is not None:
                    record_evaluation(
                        stream_db,
                        stream_user,
                        question,
                        content,
                        citations,
                        len(results),
                        used_stream=True,
                        message_id=reply.id,
                        extra={
                            "rewritten_query": _safe_text(query) or "",
                            "query_rewritten_by_llm": used_llm,
                            "history_turns": len(history),
                            "document_id": str(document_id) if document_id else None,
                            "tags": tags,
                        },
                    )
                    await stream_db.commit()
                yield _sse(
                    "done", ChatMessageOut.model_validate(reply).model_dump(mode="json")
                )
            except SanitizationError as exc:
                logger.error("Anonimizzazione bloccata per la chat %s", session_uuid)
                yield _sse("error", {"message": str(exc)})
            except Exception as exc:  # noqa: BLE001 - errore segnalato al client
                if settings.privacy_anon:
                    logger.error("Streaming RAG fallito per la chat %s", session_uuid)
                    message = "Generazione non riuscita. Riprova tra poco."
                else:
                    logger.exception("Streaming RAG fallito per la chat %s", session_uuid)
                    message = f"Generazione non riuscita: {exc}"
                yield _sse("error", {"message": message})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@router.post("/messages/{message_id}/feedback", response_model=FeedbackOut)
async def give_feedback(
    message_id: uuid.UUID,
    payload: FeedbackIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AnswerFeedback:
    message = await db.get(ChatMessage, message_id)
    if message is None:
        raise HTTPException(status_code=404, detail="Messaggio non trovato")
    session = await db.get(ChatSession, message.session_id)
    if session is None or session.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Messaggio non trovato")

    comment = _safe_text(payload.comment)
    feedback = await db.scalar(
        select(AnswerFeedback).where(
            AnswerFeedback.message_id == message_id,
            AnswerFeedback.user_id == current_user.id,
        )
    )
    if feedback is None:
        feedback = AnswerFeedback(
            message_id=message_id,
            user_id=current_user.id,
            rating=payload.rating,
            comment=comment,
        )
        db.add(feedback)
    else:
        feedback.rating = payload.rating
        feedback.comment = comment

    evaluation = await db.scalar(
        select(RagEvaluation).where(RagEvaluation.message_id == message_id)
    )
    if evaluation is not None:
        evaluation.feedback_rating = payload.rating
    await db.commit()
    await db.refresh(feedback)
    return feedback
