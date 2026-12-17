"""Subscriptions: the inventory the dashboard and the analysis work from."""

import uuid
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from typing import Annotated

from db.accessors.subscriptions import create_subscription, get_subscription, list_subscriptions
from db.accessors.subscriptions import normalize as normalize_key
from db.engine import get_session_maker
from db.models.subscription import Subscription
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["subscriptions"])


async def session_dependency() -> AsyncIterator[AsyncSession]:
    async with get_session_maker()() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(session_dependency)]


class SubscriptionCreate(BaseModel):
    vendor: str = Field(min_length=1, max_length=200)
    service_name: str = Field(min_length=1, max_length=200)
    category: str = "other"
    scope: str = "unknown"
    amount_cents: int = Field(default=0, ge=0)
    currency: str = "EUR"
    periodicity: str = "unknown"
    notes: str = ""


class SubscriptionUpdate(BaseModel):
    scope: str | None = None
    status: str | None = None
    amount_cents: int | None = Field(default=None, ge=0)
    periodicity: str | None = None
    category: str | None = None
    notes: str | None = None


class SubscriptionRead(BaseModel):
    id: str
    vendor: str
    service_name: str
    category: str
    scope: str
    status: str
    amount_cents: int
    currency: str
    periodicity: str
    source: str
    next_renewal_at: str | None = None
    notes: str

    @classmethod
    def of(cls, row: Subscription) -> "SubscriptionRead":
        return cls(
            id=str(row.id),
            vendor=row.vendor,
            service_name=row.service_name,
            category=row.category,
            scope=row.scope,
            status=row.status,
            amount_cents=row.amount_cents,
            currency=row.currency,
            periodicity=row.periodicity,
            source=row.source,
            next_renewal_at=row.next_renewal_at.isoformat() if row.next_renewal_at else None,
            notes=row.notes,
        )


@router.get("", operation_id="list_subscriptions", summary="List every subscription in the inventory")
async def list_all(session: SessionDep) -> list[SubscriptionRead]:
    rows = await list_subscriptions(session)
    return [SubscriptionRead.of(row) for row in rows]


@router.post("", operation_id="create_subscription", summary="Add a subscription by hand")
async def create(payload: SubscriptionCreate, session: SessionDep) -> SubscriptionRead:
    row = Subscription(
        vendor_key=normalize_key(payload.vendor),
        service_key=normalize_key(payload.service_name),
        vendor=payload.vendor,
        service_name=payload.service_name,
        category=payload.category,
        scope=payload.scope,
        amount_cents=payload.amount_cents,
        currency=payload.currency,
        periodicity=payload.periodicity,
        source="manual",
        notes=payload.notes,
    )
    await create_subscription(session, row)
    await session.commit()
    return SubscriptionRead.of(row)


@router.patch("/{row_id}", operation_id="update_subscription", summary="Correct or complete a subscription")
async def update(row_id: str, payload: SubscriptionUpdate, session: SessionDep) -> SubscriptionRead:
    row = await get_subscription(session, row_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Subscription not found")
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(row, field, value)
    row.updated_at = datetime.now(timezone.utc)
    session.add(row)
    await session.commit()
    return SubscriptionRead.of(row)


@router.delete("/{row_id}", operation_id="delete_subscription", summary="Remove a subscription from the inventory")
async def delete(row_id: str, session: SessionDep) -> dict[str, bool]:
    row = await get_subscription(session, row_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Subscription not found")
    await session.delete(row)
    await session.commit()
    return {"deleted": True}
