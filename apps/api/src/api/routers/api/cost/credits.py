"""Credits: bank loans and prepaid balances, pro and perso, mostly entered by hand."""

import uuid
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from typing import Annotated

from db.accessors.credits import create_credit, get_credit, list_credits
from db.engine import get_session_maker
from db.models.credit import Credit
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["credits"])


async def session_dependency() -> AsyncIterator[AsyncSession]:
    async with get_session_maker()() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(session_dependency)]


class CreditCreate(BaseModel):
    kind: str = "loan"
    name: str = Field(min_length=1, max_length=200)
    provider: str = ""
    scope: str = "unknown"
    initial_amount_cents: int | None = Field(default=None, ge=0)
    remaining_principal_cents: int | None = Field(default=None, ge=0)
    monthly_payment_cents: int | None = Field(default=None, ge=0)
    interest_rate: float | None = Field(default=None, ge=0)
    balance_cents: int | None = Field(default=None, ge=0)
    used_cents: int | None = Field(default=None, ge=0)
    notes: str = ""


class CreditUpdate(BaseModel):
    scope: str | None = None
    status: str | None = None
    remaining_principal_cents: int | None = Field(default=None, ge=0)
    monthly_payment_cents: int | None = Field(default=None, ge=0)
    interest_rate: float | None = Field(default=None, ge=0)
    balance_cents: int | None = Field(default=None, ge=0)
    used_cents: int | None = Field(default=None, ge=0)
    notes: str | None = None


class CreditRead(BaseModel):
    id: str
    kind: str
    name: str
    provider: str
    scope: str
    status: str
    currency: str
    initial_amount_cents: int | None = None
    remaining_principal_cents: int | None = None
    monthly_payment_cents: int | None = None
    interest_rate: float | None = None
    balance_cents: int | None = None
    used_cents: int | None = None
    source: str
    notes: str

    @classmethod
    def of(cls, row: Credit) -> "CreditRead":
        return cls(
            id=str(row.id),
            kind=row.kind,
            name=row.name,
            provider=row.provider,
            scope=row.scope,
            status=row.status,
            currency=row.currency,
            initial_amount_cents=row.initial_amount_cents,
            remaining_principal_cents=row.remaining_principal_cents,
            monthly_payment_cents=row.monthly_payment_cents,
            interest_rate=row.interest_rate,
            balance_cents=row.balance_cents,
            used_cents=row.used_cents,
            source=row.source,
            notes=row.notes,
        )


@router.get("", operation_id="list_credits", summary="List every credit in the inventory")
async def list_all(session: SessionDep) -> list[CreditRead]:
    rows = await list_credits(session)
    return [CreditRead.of(row) for row in rows]


@router.post("", operation_id="create_credit", summary="Add a credit by hand")
async def create(payload: CreditCreate, session: SessionDep) -> CreditRead:
    row = Credit(
        kind=payload.kind,
        name=payload.name,
        provider=payload.provider,
        scope=payload.scope,
        initial_amount_cents=payload.initial_amount_cents,
        remaining_principal_cents=payload.remaining_principal_cents,
        monthly_payment_cents=payload.monthly_payment_cents,
        interest_rate=payload.interest_rate,
        balance_cents=payload.balance_cents,
        used_cents=payload.used_cents,
        source="manual",
        notes=payload.notes,
    )
    await create_credit(session, row)
    await session.commit()
    return CreditRead.of(row)


@router.patch("/{row_id}", operation_id="update_credit", summary="Correct or complete a credit")
async def update(row_id: str, payload: CreditUpdate, session: SessionDep) -> CreditRead:
    row = await get_credit(session, row_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Credit not found")
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(row, field, value)
    row.updated_at = datetime.now(timezone.utc)
    session.add(row)
    await session.commit()
    return CreditRead.of(row)


@router.delete("/{row_id}", operation_id="delete_credit", summary="Remove a credit from the inventory")
async def delete(row_id: str, session: SessionDep) -> dict[str, bool]:
    row = await get_credit(session, row_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Credit not found")
    await session.delete(row)
    await session.commit()
    return {"deleted": True}
