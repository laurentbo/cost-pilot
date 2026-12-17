"""Reads and writes for the ``credits`` table."""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models.credit import Credit


async def list_credits(session: AsyncSession) -> list[Credit]:
    statement = select(Credit).order_by("kind", "name")
    return list((await session.scalars(statement)).all())


async def create_credit(session: AsyncSession, row: Credit) -> Credit:
    session.add(row)
    return row


async def get_credit(session: AsyncSession, row_id: str) -> Credit | None:
    return await session.get(Credit, row_id)


async def touch(session: AsyncSession, row: Credit) -> Credit:
    row.updated_at = datetime.now(timezone.utc)
    session.add(row)
    return row
