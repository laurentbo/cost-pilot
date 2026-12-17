"""A recurring paid service, pro or perso, extracted from invoices or entered by hand."""

import uuid
from datetime import date, datetime

from sqlalchemy import JSON, Column, DateTime
from sqlmodel import Field, SQLModel


class Subscription(SQLModel, table=True):
    __tablename__ = "subscriptions"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    # Normalized identity: the dedupe key a scan matches against.
    vendor_key: str = Field(index=True)
    service_key: str = Field(index=True)
    # What the user reads.
    vendor: str
    service_name: str
    category: str = "other"
    scope: str = "unknown"  # pro | perso | unknown
    status: str = "active"  # active | cancelled | unknown
    amount_cents: int = 0
    currency: str = "EUR"
    periodicity: str = "unknown"  # weekly | monthly | quarterly | yearly | one_shot | unknown
    next_renewal_at: date | None = None
    # Where the row came from; a manual edit wins over a later scan.
    source: str = "manual"  # email | manual
    last_email_id: str | None = None
    last_seen_at: datetime | None = Field(default=None, sa_column=Column(DateTime(timezone=True)))
    # Extra facts the extraction or the user added, free-form.
    notes: str = ""
    extra: dict = Field(default_factory=dict, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=datetime.now, sa_column=Column(DateTime(timezone=True)))
    updated_at: datetime = Field(default_factory=datetime.now, sa_column=Column(DateTime(timezone=True)))
