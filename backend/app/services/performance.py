"""Benchmark riproducibili delle fasi della pipeline RAG."""

import statistics

from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas import BenchmarkIn, BenchmarkOut
from app.services.rag import answer, retrieve

STAGES = ("embedding", "vector_search", "fulltext_search", "rerank", "generation")


async def run_benchmark(
    db: AsyncSession, payload: BenchmarkIn, user_id: str, is_admin: bool
) -> BenchmarkOut:
    runs: list[dict] = []
    for _ in range(payload.repeats):
        timings: dict[str, float] = {}
        results = await retrieve(
            db,
            payload.query,
            user_id,
            is_admin,
            limit=payload.top_k,
            mode=payload.mode,
            rerank=payload.mode == "rerank",
            include_summary=False,
            timings=timings,
        )
        await answer(payload.query, results, timings=timings)
        runs.append(
            {
                "stages_ms": {key: timings.get(key, 0.0) for key in STAGES},
                "total_ms": round(sum(timings.values()), 2),
                "retrieved": len(results),
            }
        )
    averages = {
        key: round(statistics.mean(run["stages_ms"][key] for run in runs), 2)
        for key in STAGES
    }
    averages["total"] = round(statistics.mean(run["total_ms"] for run in runs), 2)
    return BenchmarkOut(
        query=payload.query,
        mode=payload.mode,
        repeats=payload.repeats,
        runs=runs,
        averages_ms=averages,
    )
