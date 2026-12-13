"""Schreibgeschützte Abfrage-API für namentliche Bundestag-Abstimmungen.

Alle Antworten sind Aggregationen über die Datenbank – nichts wird interpoliert oder
ergänzt. Namensmehrdeutigkeiten werden als ``ambiguous`` mit den konkreten Treffern
gemeldet, fehlende Personen als ``not_found``; die Aufschlüsselung des Stimmverhaltens
geht immer mit. Der Token-Schutz (``X-API-Token``) ist Pflicht: Ist kein Token
konfiguriert, antwortet die API mit 503 statt offen zu helfen.
"""

from datetime import date
from typing import Annotated, Literal

from bundestag.normalize import normalize_name
from db.engine import get_session_maker
from db.models.bundestag_ingest_run import BundestagIngestRun
from db.models.bundestag_vote import BundestagVote
from db.models.bundestag_vote_cast import BundestagVoteCast
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

router = APIRouter()

VOTE_ORDER = ("ja", "nein", "enthaltung", "ungueltig", "nicht_abgegeben")


class DependencyCount(BaseModel):
    total_votes: int
    total_casts: int
    first_vote_date: str | None
    last_vote_date: str | None
    last_successful_ingest: str | None


class PersonMatch(BaseModel):
    mp_name: str
    faction: str | None
    vote_count: int
    first_vote_date: str | None
    last_vote_date: str | None


class PersonsResponse(BaseModel):
    query: str
    matches: list[PersonMatch]


class VoteRow(BaseModel):
    vote_date: str
    title: str
    vote: str


class AttendanceResponse(BaseModel):
    status: Literal["found", "ambiguous", "not_found"]
    name_query: str
    matches: list[PersonMatch] = []
    period: dict[str, str | None] = {}
    votes_in_period: int = 0
    participated: int = 0
    breakdown: dict[str, int] = {}
    per_vote: list[VoteRow] = []
    data_stand: str | None = None


async def _session():
    session_maker = get_session_maker()
    async with session_maker() as session:
        yield session


async def _data_stand(session) -> tuple[int, int, str | None, str | None, str | None]:
    total_votes = int((await session.execute(select(func.count()).select_from(BundestagVote))).scalar_one())
    total_casts = int((await session.execute(select(func.count()).select_from(BundestagVoteCast))).scalar_one())
    bounds = (
        await session.execute(select(func.min(BundestagVote.vote_date), func.max(BundestagVote.vote_date)))
    ).one()
    last_ingest = (
        await session.execute(
            select(func.max(BundestagIngestRun.finished_at)).where(BundestagIngestRun.status == "success")
        )
    ).scalar_one()
    first = bounds[0].isoformat() if bounds[0] else None
    last = bounds[1].isoformat() if bounds[1] else None
    return total_votes, total_casts, first, last, last_ingest.isoformat() if last_ingest else None


async def _last_successful_ingest(session) -> str | None:
    last_ingest = (
        await session.execute(
            select(func.max(BundestagIngestRun.finished_at)).where(BundestagIngestRun.status == "success")
        )
    ).scalar_one()
    return last_ingest.isoformat() if last_ingest else None


async def _votes_in_period(session, start: date | None, end: date | None) -> int:
    statement = select(func.count()).select_from(BundestagVote)
    if start:
        statement = statement.where(BundestagVote.vote_date >= start)
    if end:
        statement = statement.where(BundestagVote.vote_date <= end)
    return int((await session.execute(statement)).scalar_one())


@router.get("/data-stand", operation_id="votes_data_stand", summary="Datenstand: Umfang und letzter Ingest")
async def data_stand(session=Depends(_session)) -> DependencyCount:
    try:
        total_votes, total_casts, first, last, last_ingest = await _data_stand(session)
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail=f"database unavailable: {error}") from error
    return DependencyCount(
        total_votes=total_votes,
        total_casts=total_casts,
        first_vote_date=first,
        last_vote_date=last,
        last_successful_ingest=last_ingest,
    )


@router.get("/persons", operation_id="votes_persons", summary="Personensuche über normalisierte Namen")
async def persons(
    q: Annotated[str, Query(min_length=2, max_length=120)],
    limit: Annotated[int, Query(ge=1, le=25)] = 10,
    session=Depends(_session),
) -> PersonsResponse:
    try:
        normalized = normalize_name(q)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    statement = (
        select(
            BundestagVoteCast.mp_name,
            BundestagVoteCast.faction,
            func.count(BundestagVoteCast.id).label("vote_count"),
            func.min(BundestagVote.vote_date),
            func.max(BundestagVote.vote_date),
        )
        .join(BundestagVote, BundestagVote.id == BundestagVoteCast.vote_id)
        .where(BundestagVoteCast.name_normalized.like(f"%{normalized}%"))
        .group_by(BundestagVoteCast.mp_name, BundestagVoteCast.faction)
        .order_by(func.count(BundestagVoteCast.id).desc())
        .limit(limit)
    )
    rows = (await session.execute(statement)).all()
    return PersonsResponse(
        query=q,
        matches=[
            PersonMatch(
                mp_name=row.mp_name,
                faction=row.faction,
                vote_count=int(row.vote_count),
                first_vote_date=row[3].isoformat() if row[3] else None,
                last_vote_date=row[4].isoformat() if row[4] else None,
            )
            for row in rows
        ],
    )


def _parse_period(from_date: str | None, to_date: str | None) -> tuple[date | None, date | None]:
    parsed: list[date | None] = []
    for raw in (from_date, to_date):
        if raw is None:
            parsed.append(None)
            continue
        try:
            parsed.append(date.fromisoformat(raw))
        except ValueError as error:
            raise HTTPException(status_code=422, detail=f"invalid ISO date: {raw}") from error
    if parsed[0] and parsed[1] and parsed[0] > parsed[1]:
        raise HTTPException(status_code=422, detail="from_date is after to_date")
    return parsed[0], parsed[1]


@router.get("/attendance", operation_id="votes_attendance", summary="Teilnahme einer Person in einem Zeitraum")
async def attendance(
    name: Annotated[str, Query(min_length=2, max_length=120)],
    from_date: Annotated[str | None, Query(alias="from")] = None,
    to_date: Annotated[str | None, Query(alias="to")] = None,
    session=Depends(_session),
) -> AttendanceResponse:
    start, end = _parse_period(from_date, to_date)
    try:
        normalized = normalize_name(name)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    last_ingest = await _last_successful_ingest(session)
    total_votes = await _votes_in_period(session, start, end)

    person_rows = (
        await session.execute(
            select(BundestagVoteCast.mp_name, BundestagVoteCast.faction)
            .where(BundestagVoteCast.name_normalized == normalized)
            .group_by(BundestagVoteCast.mp_name, BundestagVoteCast.faction)
        )
    ).all()

    def _match_row(row) -> PersonMatch:
        return PersonMatch(mp_name=row.mp_name, faction=row.faction)

    if not person_rows:
        return AttendanceResponse(
            status="not_found",
            name_query=name,
            period={"from": start.isoformat() if start else None, "to": end.isoformat() if end else None},
            votes_in_period=total_votes,
            data_stand=last_ingest,
        )

    if len(person_rows) > 1:
        counts = (
            await session.execute(
                select(BundestagVoteCast.mp_name, BundestagVoteCast.faction, func.count(BundestagVoteCast.id))
                .where(BundestagVoteCast.name_normalized == normalized)
                .group_by(BundestagVoteCast.mp_name, BundestagVoteCast.faction)
            )
        ).all()
        count_by_person = {(row.mp_name, row.faction): int(row[2]) for row in counts}
        bounds = (
            await session.execute(
                select(
                    BundestagVoteCast.mp_name,
                    BundestagVoteCast.faction,
                    func.min(BundestagVote.vote_date),
                    func.max(BundestagVote.vote_date),
                )
                .join(BundestagVote, BundestagVote.id == BundestagVoteCast.vote_id)
                .where(BundestagVoteCast.name_normalized == normalized)
                .group_by(BundestagVoteCast.mp_name, BundestagVoteCast.faction)
            )
        ).all()
        bounds_by_person = {(row.mp_name, row.faction): (row[2], row[3]) for row in bounds}
        matches = [
            PersonMatch(
                mp_name=row.mp_name,
                faction=row.faction,
                vote_count=count_by_person.get((row.mp_name, row.faction), 0),
                first_vote_date=bounds_by_person[(row.mp_name, row.faction)][0].isoformat()
                if bounds_by_person.get((row.mp_name, row.faction), (None, None))[0]
                else None,
                last_vote_date=bounds_by_person[(row.mp_name, row.faction)][1].isoformat()
                if bounds_by_person.get((row.mp_name, row.faction), (None, None))[1]
                else None,
            )
            for row in person_rows
        ]
        return AttendanceResponse(
            status="ambiguous",
            name_query=name,
            matches=matches,
            period={"from": start.isoformat() if start else None, "to": end.isoformat() if end else None},
            votes_in_period=total_votes,
            data_stand=last_ingest,
        )

    person = person_rows[0]
    vote_count_statement = (
        select(func.count(BundestagVoteCast.id))
        .join(BundestagVote, BundestagVote.id == BundestagVoteCast.vote_id)
        .where(
            BundestagVoteCast.name_normalized == normalized,
            BundestagVoteCast.mp_name == person.mp_name,
        )
    )
    if start:
        vote_count_statement = vote_count_statement.where(BundestagVote.vote_date >= start)
    if end:
        vote_count_statement = vote_count_statement.where(BundestagVote.vote_date <= end)
    participated = int((await session.execute(vote_count_statement)).scalar_one())

    breakdown = {value: 0 for value in VOTE_ORDER}
    breakdown_statement = (
        select(BundestagVoteCast.vote, func.count(BundestagVoteCast.id))
        .join(BundestagVote, BundestagVote.id == BundestagVoteCast.vote_id)
        .where(
            BundestagVoteCast.name_normalized == normalized,
            BundestagVoteCast.mp_name == person.mp_name,
        )
        .group_by(BundestagVoteCast.vote)
    )
    if start:
        breakdown_statement = breakdown_statement.where(BundestagVote.vote_date >= start)
    if end:
        breakdown_statement = breakdown_statement.where(BundestagVote.vote_date <= end)
    for value, count in (await session.execute(breakdown_statement)).all():
        breakdown[value] = int(count)

    per_vote_statement = (
        select(BundestagVote.vote_date, BundestagVote.title, BundestagVoteCast.vote)
        .join(BundestagVote, BundestagVote.id == BundestagVoteCast.vote_id)
        .where(
            BundestagVoteCast.name_normalized == normalized,
            BundestagVoteCast.mp_name == person.mp_name,
        )
        .order_by(BundestagVote.vote_date.desc())
        .limit(200)
    )
    if start:
        per_vote_statement = per_vote_statement.where(BundestagVote.vote_date >= start)
    if end:
        per_vote_statement = per_vote_statement.where(BundestagVote.vote_date <= end)
    per_vote = [
        VoteRow(vote_date=row[0].isoformat(), title=row[1], vote=row[2])
        for row in (await session.execute(per_vote_statement)).all()
    ]

    return AttendanceResponse(
        status="found",
        name_query=name,
        matches=[_match_row(person)],
        period={"from": start.isoformat() if start else None, "to": end.isoformat() if end else None},
        votes_in_period=total_votes,
        participated=participated,
        breakdown=breakdown,
        per_vote=per_vote,
        data_stand=last_ingest,
    )

