"""Engineering Edition: benchmark, sicurezza dei prompt, ricerche salvate e fork chat."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.deps import get_current_user
from app.models import ChatMessage, ChatSession, SavedSearch, User
from app.schemas import (
    BenchmarkIn,
    BenchmarkOut,
    ChatForkIn,
    ChatSessionOut,
    InjectionScanIn,
    InjectionScanOut,
    InjectionSuiteOut,
    MessageAck,
    SavedSearchIn,
    SavedSearchOut,
)
from app.services.audit import record_audit
from app.services.privacy import (
    SanitizationError,
    safe_search_filters,
    sanitize_or_raise,
)
from app.services.performance import run_benchmark
from app.services.prompt_safety import (
    detect_injection,
    run_injection_suite,
    sanitize_context,
)

router = APIRouter(tags=["engineering"])


@router.post("/performance/benchmark", response_model=BenchmarkOut)
async def benchmark(
    payload: BenchmarkIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BenchmarkOut:
    return await run_benchmark(
        db, payload, current_user.id, current_user.role == "admin"
    )


@router.post("/security/injection/scan", response_model=InjectionScanOut)
async def scan_injection(
    payload: InjectionScanIn,
    current_user: User = Depends(get_current_user),
) -> InjectionScanOut:
    return InjectionScanOut(
        patterns=detect_injection(payload.text),
        sanitized_preview=sanitize_context(payload.text[:400]),
    )


@router.post("/security/injection/suite", response_model=InjectionSuiteOut)
async def injection_suite(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> InjectionSuiteOut:
    result = await run_injection_suite(db, current_user)
    record_audit(
        db,
        current_user,
        "security.injection_suite",
        detail={"passed": result["passed"], "total": result["total"]},
        request=request,
    )
    await db.commit()
    return InjectionSuiteOut(**result)


@router.get("/search/saved", response_model=list[SavedSearchOut])
async def list_saved_searches(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SavedSearch]:
    return list(
        (
            await db.scalars(
                select(SavedSearch)
                .where(SavedSearch.owner_id == current_user.id)
                .order_by(SavedSearch.created_at.desc())
            )
        ).all()
    )


@router.post(
    "/search/saved", response_model=SavedSearchOut, status_code=status.HTTP_201_CREATED
)
async def save_search(
    payload: SavedSearchIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SavedSearch:
    try:
        name = sanitize_or_raise(payload.name.strip())
        query = sanitize_or_raise(payload.query.strip())
        filters = safe_search_filters(payload.filters or {})
    except SanitizationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    entry = SavedSearch(
        owner_id=current_user.id,
        name=name,
        query=query,
        filters=filters,
    )
    db.add(entry)
    await db.commit()
    await db.refresh(entry)
    return entry


@router.delete("/search/saved/{search_id}", response_model=MessageAck)
async def delete_saved_search(
    search_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageAck:
    entry = await db.get(SavedSearch, search_id)
    if entry is None or entry.owner_id != current_user.id:
        raise HTTPException(status_code=404, detail="Ricerca salvata non trovata")
    await db.delete(entry)
    await db.commit()
    return MessageAck(message="Ricerca salvata eliminata")


@router.post(
    "/chat/sessions/{session_id}/branch",
    response_model=ChatSessionOut,
    status_code=status.HTTP_201_CREATED,
)
async def branch_session(
    session_id: uuid.UUID,
    payload: ChatForkIn,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ChatSession:
    source = await db.get(ChatSession, session_id)
    if source is None or source.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Chat non trovata")
    message = await db.get(ChatMessage, payload.message_id)
    if message is None or message.session_id != source.id:
        raise HTTPException(status_code=404, detail="Messaggio non trovato")
    history = (
        await db.scalars(
            select(ChatMessage)
            .where(ChatMessage.session_id == source.id)
            .where(ChatMessage.created_at <= message.created_at)
            .order_by(ChatMessage.created_at.asc())
        )
    ).all()
    try:
        title = sanitize_or_raise((payload.title or f"{source.title} — fork").strip())[:200]
        tags = (
            [sanitize_or_raise(tag) for tag in source.tags or []]
            if settings.privacy_anon
            else source.tags
        )
    except SanitizationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    fork = ChatSession(
        user_id=current_user.id,
        title=title,
        document_id=source.document_id,
        tags=tags,
        parent_session_id=source.id,
        branch_message_id=message.id,
    )
    db.add(fork)
    await db.flush()
    for item in history:
        db.add(
            ChatMessage(
                session_id=fork.id,
                role=item.role,
                content=item.content,
                citations=item.citations,
            )
        )
    record_audit(
        db,
        current_user,
        "chat.branch",
        target_type="chat_session",
        target_id=fork.id,
        detail={"source": str(source.id), "message": str(message.id)},
        request=request,
    )
    await db.commit()
    await db.refresh(fork)
    return fork
