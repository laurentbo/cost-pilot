"""Reads and writes for the ``subscriptions`` table, with the scan's dedupe upsert."""

import re
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col

from db.models.subscription import Subscription

_MULTISPACE = re.compile(r"\s+")


def normalize(value: str) -> str:
    """The dedupe key form of a vendor or service name: casefolded, single-spaced, trimmed."""
    return _MULTISPACE.sub(" ", value.strip().casefold())


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


async def upsert_from_scan(session: AsyncSession, candidate: Subscription) -> tuple[Subscription, bool]:
    """Insert or merge one scanned subscription; ``True`` when a new row was created.

    A row matches on vendor and service keys. The scan fills gaps and refreshes facts a manual
    row keeps: an explicit ``scope`` or ``status`` on the stored row wins over ``unknown``.
    """
    statement = select(Subscription).where(
        col(Subscription.vendor_key) == candidate.vendor_key,
        col(Subscription.service_key) == candidate.service_key,
    )
    existing = (await session.scalars(statement)).first()
    if existing is None:
        session.add(candidate)
        return candidate, True

    if candidate.amount_cents:
        existing.amount_cents = candidate.amount_cents
    if candidate.currency:
        existing.currency = candidate.currency
    if candidate.periodicity != "unknown":
        existing.periodicity = candidate.periodicity
    if existing.scope == "unknown" and candidate.scope != "unknown":
        existing.scope = candidate.scope
    if existing.status == "unknown" and candidate.status != "unknown":
        existing.status = candidate.status
    if candidate.next_renewal_at:
        existing.next_renewal_at = candidate.next_renewal_at
    if candidate.category != "other":
        existing.category = candidate.category
    existing.source = "email"
    existing.last_email_id = candidate.last_email_id
    existing.last_seen_at = _as_utc(candidate.last_seen_at) if candidate.last_seen_at else None
    existing.updated_at = datetime.now(timezone.utc)
    session.add(existing)
    return existing, False


async def list_subscriptions(session: AsyncSession) -> list[Subscription]:
    statement = select(Subscription).order_by("vendor_key")
    return list((await session.scalars(statement)).all())


async def create_subscription(session: AsyncSession, row: Subscription) -> Subscription:
    session.add(row)
    return row


async def get_subscription(session: AsyncSession, row_id: str) -> Subscription | None:
    return await session.get(Subscription, row_id)
