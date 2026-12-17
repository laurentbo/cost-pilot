"""A credit, bank loan or prepaid service balance, pro or perso."""

import uuid
from datetime import date, datetime

from sqlalchemy import JSON, Column, DateTime
from sqlmodel import Field, SQLModel


class Credit(SQLModel, table=True):
    __tablename__ = "credits"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    kind: str = "loan"  # loan | prepaid
    name: str
    # The bank or the service the credit sits with.
    provider: str = ""
    scope: str = "unknown"  # pro | perso | unknown
    status: str = "active"  # active | closed | exhausted | unknown
    currency: str = "EUR"
    # A loan: what was borrowed, what is still owed, what it costs each month.
    initial_amount_cents: int | None = None
    remaining_principal_cents: int | None = None
    monthly_payment_cents: int | None = None
    interest_rate: float | None = None
    end_date: date | None = None
    # A prepaid balance: what is on it and what was consumed.
    balance_cents: int | None = None
    used_cents: int | None = None
    source: str = "manual"  # email | manual
    last_email_id: str | None = None
    notes: str = ""
    extra: dict = Field(default_factory=dict, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=datetime.now, sa_column=Column(DateTime(timezone=True)))
    updated_at: datetime = Field(default_factory=datetime.now, sa_column=Column(DateTime(timezone=True)))
