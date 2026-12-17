"""Recommendations: what the analysis proposed, and the user's review of each."""

import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from db.accessors.recommendations import list_by_run, list_latest, review
from db.engine import get_session_maker
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["recommendations"])


async def session_dependency() -> AsyncIterator[AsyncSession]:
    async with get_session_maker()() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(session_dependency)]


class RecommendationRead(BaseModel):
    id: str
    run_id: str
    target_type: str
    target_id: str
    related_ids: list[str]
    action: str
    title: str
    rationale: str
    estimated_savings_cents: int
    confidence: str
    status: str


class ReviewRequest(BaseModel):
    status: str = Field(description="accepted | rejected | done")


@router.get("", operation_id="list_recommendations", summary="Recommendations, latest first")
async def list_all(
    session: SessionDep,
    run_id: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[RecommendationRead]:
    if run_id:
        try:
            parsed = uuid.UUID(run_id)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="run_id must be a UUID") from exc
        rows = await list_by_run(session, parsed)
    else:
        rows = await list_latest(session, limit=limit)
    return [
        RecommendationRead(
            id=str(row.id),
            run_id=str(row.run_id),
            target_type=row.target_type,
            target_id=str(row.target_id),
            related_ids=[str(rid) for rid in row.related_ids],
            action=row.action,
            title=row.title,
            rationale=row.rationale,
            estimated_savings_cents=row.estimated_savings_cents,
            confidence=row.confidence,
            status=row.status,
        )
        for row in rows
    ]


@router.post("/{row_id}/review", operation_id="review_recommendation", summary="Accept, reject or complete one recommendation")
async def review_one(row_id: str, payload: ReviewRequest, session: SessionDep) -> RecommendationRead:
    row = await review(session, row_id, payload.status)
    if row is None:
        raise HTTPException(status_code=404, detail="Recommendation not found, or status not one of accepted/rejected/done")
    await session.commit()
    return RecommendationRead(
        id=str(row.id),
        run_id=str(row.run_id),
        target_type=row.target_type,
        target_id=str(row.target_id),
        related_ids=[str(rid) for rid in row.related_ids],
        action=row.action,
        title=row.title,
        rationale=row.rationale,
        estimated_savings_cents=row.estimated_savings_cents,
        confidence=row.confidence,
        status=row.status,
    )
