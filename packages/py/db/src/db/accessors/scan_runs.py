"""Reads and writes for the ``scan_runs`` table: one row per Gmail scan or analysis."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col

from db.models.scan_run import ScanRun


async def create_run(session: AsyncSession, kind: str, execution_id: str | None = None) -> ScanRun:
    run = ScanRun(kind=kind, execution_id=execution_id)
    session.add(run)
    return run


async def finish_run(
    session: AsyncSession,
    run_id: str | uuid.UUID,
    *,
    status: str,
    emails_scanned: int = 0,
    subscriptions_found: int = 0,
    credits_found: int = 0,
    recommendations_found: int = 0,
    total_savings_cents: int = 0,
    error: str | None = None,
) -> None:
    run = await session.get(ScanRun, uuid.UUID(str(run_id)))
    if run is None:
        return
    run.status = status
    run.emails_scanned = emails_scanned
    run.subscriptions_found = subscriptions_found
    run.credits_found = credits_found
    run.recommendations_found = recommendations_found
    run.total_savings_cents = total_savings_cents
    run.error = error
    run.finished_at = datetime.now(timezone.utc)
    session.add(run)


async def get_run(session: AsyncSession, run_id: str) -> ScanRun | None:
    return await session.get(ScanRun, uuid.UUID(run_id))


async def list_runs(session: AsyncSession, limit: int = 20) -> list[ScanRun]:
    statement = select(ScanRun).order_by(col(ScanRun.created_at).desc()).limit(limit)
    return list((await session.scalars(statement)).all())


async def latest_run(session: AsyncSession, kind: str) -> ScanRun | None:
    statement = (
        select(ScanRun).where(col(ScanRun.kind) == kind).order_by(col(ScanRun.created_at).desc()).limit(1)
    )
    return (await session.scalars(statement)).first()


async def find_run_by_execution(session: AsyncSession, execution_id: str) -> ScanRun | None:
    statement = select(ScanRun).where(col(ScanRun.execution_id) == execution_id).limit(1)
    return (await session.scalars(statement)).first()
