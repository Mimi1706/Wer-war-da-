"""Protokoll eines Ingestion-Laufs: der Datenstand, auf den sich Antworten beziehen."""

import uuid
from datetime import datetime

from db._utc import utc_now_naive
from sqlmodel import Field, SQLModel


class BundestagIngestRun(SQLModel, table=True):
    __tablename__ = "bundestag_ingest_runs"

    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    started_at: datetime = Field(default_factory=utc_now_naive)
    finished_at: datetime | None = None
    status: str = Field(default="running")  # running | success | failed
    votes_found: int = 0
    votes_new: int = 0
    casts_upserted: int = 0
    error: str | None = None
