"""Reads and writes for the ``recommendations`` table."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col

from db.models.recommendation import Recommendation

_REVIEW_STATUSES = {"accepted", "rejected", "done"}


async def save_all(session: AsyncSession, rows: list[Recommendation]) -> list[Recommendation]:
    session.add_all(rows)
    return rows


async def list_by_run(session: AsyncSession, run_id: uuid.UUID) -> list[Recommendation]:
    statement = (
        select(Recommendation)
        .where(col(Recommendation.run_id) == run_id)
        .order_by(col(Recommendation.estimated_savings_cents).desc())
    )
    return list((await session.scalars(statement)).all())


async def list_latest(session: AsyncSession, limit: int = 50) -> list[Recommendation]:
    statement = (
        select(Recommendation)
        .order_by(col(Recommendation.created_at).desc(), col(Recommendation.estimated_savings_cents).desc())
        .limit(limit)
    )
    return list((await session.scalars(statement)).all())


async def review(session: AsyncSession, row_id: str, status: str) -> Recommendation | None:
    """Set one recommendation's review status; ``None`` when the row or the status is unknown."""
    if status not in _REVIEW_STATUSES:
        return None
    row = await session.get(Recommendation, uuid.UUID(row_id))
    if row is None:
        return None
    row.status = status
    session.add(row)
    return row
