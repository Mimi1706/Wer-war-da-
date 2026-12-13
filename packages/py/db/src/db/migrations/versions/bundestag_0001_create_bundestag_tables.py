"""Create the Bundestag voting tables (votes, vote casts, ingest runs).

Revision ID: bundestag_0001
Revises:
Create Date: 2026-12-13

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "bundestag_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = "bundestag"
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "bundestag_votes",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("vote_date", sa.Date(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("wahlperiode", sa.Integer(), nullable=False),
        sa.Column("source_url", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_url", name="uq_bundestag_votes_source_url"),
    )
    op.create_index("ix_bundestag_votes_vote_date", "bundestag_votes", ["vote_date"])

    op.create_table(
        "bundestag_vote_casts",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("vote_id", sa.String(), nullable=False),
        sa.Column("mp_name", sa.String(), nullable=False),
        sa.Column("name_normalized", sa.String(), nullable=False),
        sa.Column("faction", sa.String(), nullable=True),
        sa.Column("vote", sa.String(), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["vote_id"], ["bundestag_votes.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("vote_id", "mp_name", "faction", name="uq_bundestag_vote_casts_person"),
    )
    op.create_index("ix_bundestag_vote_casts_name_normalized", "bundestag_vote_casts", ["name_normalized"])
    op.create_index("ix_bundestag_vote_casts_vote_id", "bundestag_vote_casts", ["vote_id"])

    op.create_table(
        "bundestag_ingest_runs",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("votes_found", sa.Integer(), nullable=False),
        sa.Column("votes_new", sa.Integer(), nullable=False),
        sa.Column("casts_upserted", sa.Integer(), nullable=False),
        sa.Column("error", sa.String(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("bundestag_ingest_runs")
    op.drop_index("ix_bundestag_vote_casts_vote_id", table_name="bundestag_vote_casts")
    op.drop_index("ix_bundestag_vote_casts_name_normalized", table_name="bundestag_vote_casts")
    op.drop_table("bundestag_vote_casts")
    op.drop_index("ix_bundestag_votes_vote_date", table_name="bundestag_votes")
    op.drop_table("bundestag_votes")
