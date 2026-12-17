"""Reads and writes for the ``email_evidence`` table: what each scanned email produced."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col

from db.models.email_evidence import EmailEvidence


async def save(session: AsyncSession, row: EmailEvidence) -> EmailEvidence:
    """Insert one evidence row unless its Gmail message is already stored, and return it."""
    statement = select(EmailEvidence).where(col(EmailEvidence.gmail_message_id) == row.gmail_message_id).limit(1)
    existing = (await session.scalars(statement)).first()
    if existing is not None:
        return existing
    session.add(row)
    return row


async def count_for_run(session: AsyncSession, run_id: uuid.UUID) -> int:
    statement = select(EmailEvidence).where(col(EmailEvidence.run_id) == run_id)
    return len(list((await session.scalars(statement)).all()))
