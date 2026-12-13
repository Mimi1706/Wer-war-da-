"""Eine einzelne Stimmabgabe in einer namentlichen Abstimmung.

``vote`` ist einer der Werte aus ``bundestag.xlsx.VOTE_VALUES``:
ja, nein, enthaltung, ungueltig, nicht_abgegeben. ``name_normalized`` ist die
Normform aus ``bundestag.normalize``; Mehrdeutigkeiten (gleiche Normform,
verschiedene Personen) werden auf API-Ebene als Rückfrage aufgelöst, nie still.
"""

import uuid
from datetime import datetime

from db._utc import utc_now_naive
from sqlalchemy import ForeignKey, Index, UniqueConstraint
from sqlmodel import Field, SQLModel


class BundestagVoteCast(SQLModel, table=True):
    __tablename__ = "bundestag_vote_casts"
    __table_args__ = (
        UniqueConstraint("vote_id", "mp_name", "faction", name="uq_bundestag_vote_casts_person"),
        Index("ix_bundestag_vote_casts_name_normalized", "name_normalized"),
        Index("ix_bundestag_vote_casts_vote_id", "vote_id"),
    )

    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    vote_id: str = Field(foreign_key="bundestag_votes.id")
    mp_name: str
    name_normalized: str
    faction: str | None = None
    vote: str
    source: str = Field(default="bundestag_xlsx")
    created_at: datetime = Field(default_factory=utc_now_naive)
