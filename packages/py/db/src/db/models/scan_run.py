"""One run of the Gmail scan or of the analysis, for the dashboard's history and polling."""

import uuid
from datetime import datetime

from sqlalchemy import JSON, Column, DateTime
from sqlmodel import Field, SQLModel


class ScanRun(SQLModel, table=True):
    __tablename__ = "scan_runs"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    kind: str  # gmail_scan | analysis
    status: str = "running"  # running | done | failed
    # The workflow execution backing the run, so the API can look it up.
    execution_id: str | None = None
    emails_scanned: int = 0
    subscriptions_found: int = 0
    credits_found: int = 0
    recommendations_found: int = 0
    total_savings_cents: int = 0
    currency: str = "EUR"
    error: str | None = None
    detail: dict = Field(default_factory=dict, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=datetime.now, sa_column=Column(DateTime(timezone=True)))
    finished_at: datetime | None = Field(default=None, sa_column=Column(DateTime(timezone=True)))
