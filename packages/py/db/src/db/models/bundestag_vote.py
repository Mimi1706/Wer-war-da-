"""Eine namentliche Abstimmung des Deutschen Bundestags (Quelle: XLSX-Liste)."""

import uuid
from datetime import date, datetime

from db._utc import utc_now_naive
from sqlalchemy import Index, UniqueConstraint
from sqlmodel import Field, SQLModel


class BundestagVote(SQLModel, table=True):
    __tablename__ = "bundestag_votes"
    __table_args__ = (
        UniqueConstraint("source_url", name="uq_bundestag_votes_source_url"),
        Index("ix_bundestag_votes_vote_date", "vote_date"),
    )

    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    vote_date: date
    title: str
    wahlperiode: int = Field(default=21)
    source_url: str
    created_at: datetime = Field(default_factory=utc_now_naive)
    updated_at: datetime = Field(default_factory=utc_now_naive)
