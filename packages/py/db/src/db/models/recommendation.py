"""An optimization the analysis proposed, traceable to the inventory rows it is about."""

import uuid
from datetime import datetime

from sqlalchemy import JSON, Column, DateTime
from sqlmodel import Field, SQLModel


class Recommendation(SQLModel, table=True):
    __tablename__ = "recommendations"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    run_id: uuid.UUID = Field(index=True)
    target_type: str  # subscription | credit
    # The inventory row the action lands on; a consolidation names several in `related_ids`.
    target_id: uuid.UUID
    related_ids: list = Field(default_factory=list, sa_column=Column(JSON))
    action: str  # cancel | downgrade | switch | consolidate | renegotiate | use_up
    title: str
    rationale: str
    estimated_savings_cents: int = 0
    currency: str = "EUR"
    confidence: str = "medium"  # high | medium | low
    status: str = "new"  # new | accepted | rejected | done
    created_at: datetime = Field(default_factory=datetime.now, sa_column=Column(DateTime(timezone=True)))
