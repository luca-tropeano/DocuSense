from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models import User
from app.schemas import (
    CompareIn,
    CompareOut,
    ExcelAnalysisIn,
    ExcelAnalysisOut,
    ExtractIn,
    ExtractOut,
    QuizCheckIn,
    QuizCheckOut,
    QuizIn,
    QuizOut,
)
from app.services.intelligence import (
    analyze_excel,
    check_answer,
    compare_documents,
    extract_structured,
    generate_quiz,
)

router = APIRouter(prefix="/intelligence", tags=["intelligence"])


@router.post("/compare", response_model=CompareOut)
async def compare(
    payload: CompareIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CompareOut:
    return await compare_documents(db, current_user, payload)


@router.post("/quiz", response_model=QuizOut)
async def quiz(
    payload: QuizIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> QuizOut:
    return await generate_quiz(db, current_user, payload)


@router.post("/quiz/check", response_model=QuizCheckOut)
async def quiz_check(
    payload: QuizCheckIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> QuizCheckOut:
    return await check_answer(db, current_user, payload)


@router.post("/extract", response_model=ExtractOut)
async def extract(
    payload: ExtractIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ExtractOut:
    return await extract_structured(db, current_user, payload)


@router.post("/excel", response_model=ExcelAnalysisOut)
async def excel(
    payload: ExcelAnalysisIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ExcelAnalysisOut:
    try:
        return await analyze_excel(db, current_user, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
