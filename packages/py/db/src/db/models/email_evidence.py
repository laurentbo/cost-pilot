"""One Gmail message a scan read, with what the extraction took from it.

Every extracted inventory row points back here, so the dashboard can show the invoice email a
number came from.
"""

import uuid
from datetime import datetime

from sqlalchemy import JSON, Column, DateTime
from sqlmodel import Field, SQLModel


class EmailEvidence(SQLModel, table=True):
    __tablename__ = "email_evidence"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    run_id: uuid.UUID = Field(index=True)
    gmail_message_id: str = Field(unique=True)
    thread_id: str | None = None
    subject: str = ""
    sender: str = ""
    received_at: datetime | None = Field(default=None, sa_column=Column(DateTime(timezone=True)))
    # What the extraction returned for this message, as a JSON payload.
    extracted: dict = Field(default_factory=dict, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=datetime.now, sa_column=Column(DateTime(timezone=True)))
