"""Ingestion namentlicher Bundestag-Abstimmungen (XLSX-Listen) in die App-Datenbank.

Deterministische Orchestrierung im Workflow, alle Effekte (HTTP, Parsing, DB) in
Aktivitäten. Fehlgeschlagene Einzeldateien werden gesammelt und im Ergebnis gemeldet;
eine systematische Parse-Fehlerquote (>50 %) lässt den Lauf sichtbar fehlschlagen,
damit ein geändertes Quellformat nicht stillschweigend zu leeren Daten führt.
"""

import datetime
from datetime import timedelta

import httpx
import mistralai.workflows as workflows
from bundestag import ListingEntry, ParsedVote, parse_listing_html, parse_vote_xlsx
from bundestag.normalize import normalize_name
from db._utc import utc_now_naive
from db.engine import get_session_maker
from db.models.bundestag_ingest_run import BundestagIngestRun
from db.models.bundestag_vote import BundestagVote
from db.models.bundestag_vote_cast import BundestagVoteCast
from pydantic import BaseModel
from sqlalchemy import delete, func, select

LIST_URL = "https://www.bundestag.de/parlament/plenum/abstimmung/liste"
USER_AGENT = "Wer-war-da-Ingestion/0.1 (+https://github.com/Mimi1706/Wer-war-da-)"
MAX_BACKFILL_PAGES = 40
SYSTEMATIC_FAILURE_RATIO = 0.5


class IngestInput(BaseModel):
    """Eingabe für einen Ingestion-Lauf.

    ``dry_run`` lädt und parst, schreibt aber nichts. ``backfill=True`` folgt der
    Seitennavigation der Listenseite (bis ``MAX_BACKFILL_PAGES``); standardmäßig wird
    nur die erste Seite gelesen. ``aw_probe`` fragt die abgeordnetenwatch-API nach
    jeweils einem Datensatz ab (Verifizierungs-Diagnose, schreibt nichts).
    """

    dry_run: bool = False
    backfill: bool = False
    max_docs: int = 60
    aw_probe: bool = False


class ListingEntryDto(BaseModel):
    title: str
    vote_date: str
    xlsx_url: str


class ParsedVoteDto(BaseModel):
    title: str
    vote_date: str
    source_url: str
    casts: list["VoteCastDto"]


class VoteCastDto(BaseModel):
    mp_name: str
    name_normalized: str
    faction: str | None
    vote: str


class ParseOutcome(BaseModel):
    parsed: ParsedVoteDto | None = None
    error: str | None = None
    source_url: str = ""


class UpsertOutcome(BaseModel):
    vote_id: str
    is_new: bool
    casts_upserted: int


class AwProbeResult(BaseModel):
    votes_sample: dict | None = None
    polls_sample: dict | None = None
    error: str | None = None


class IngestOutput(BaseModel):
    run_id: str
    dry_run: bool
    listings_found: int
    parsed_ok: int
    parse_errors: list[str]
    votes_new: int
    casts_upserted: int
    aw_probe: AwProbeResult | None = None


def _headers() -> dict[str, str]:
    return {"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"}


@workflows.activity(start_to_close_timeout=timedelta(seconds=60))
async def fetch_listing_page(page: int | None) -> list[ListingEntryDto]:
    url = LIST_URL if page is None else f"{LIST_URL}?p={page}"
    async with httpx.AsyncClient(headers=_headers(), timeout=30, follow_redirects=True) as client:
        response = await client.get(url)
        response.raise_for_status()
        html = response.text
    entries: list[ListingEntry] = parse_listing_html(html, base_url=LIST_URL)
    return [
        ListingEntryDto(title=entry.title, vote_date=entry.vote_date.isoformat(), xlsx_url=entry.xlsx_url)
        for entry in entries
    ]


@workflows.activity(start_to_close_timeout=timedelta(seconds=120))
async def download_and_parse(entry: ListingEntryDto) -> ParseOutcome:
    try:
        async with httpx.AsyncClient(headers=_headers(), timeout=60, follow_redirects=True) as client:
            response = await client.get(entry.xlsx_url)
            response.raise_for_status()
            content = response.content
        parsed: ParsedVote = parse_vote_xlsx(
            content,
            title=entry.title,
            vote_date=datetime.date.fromisoformat(entry.vote_date),
            source_url=entry.xlsx_url,
            normalize_name=normalize_name,
        )
        return ParseOutcome(
            parsed=ParsedVoteDto(
                title=parsed.title,
                vote_date=parsed.vote_date.isoformat(),
                source_url=parsed.source_url,
                casts=[
                    VoteCastDto(
                        mp_name=cast.mp_name,
                        name_normalized=cast.name_normalized,
                        faction=cast.faction,
                        vote=cast.vote,
                    )
                    for cast in parsed.casts
                ],
            ),
            source_url=entry.xlsx_url,
        )
    except Exception as error:
        return ParseOutcome(error=f"{type(error).__name__}: {error}", source_url=entry.xlsx_url)


@workflows.activity(start_to_close_timeout=timedelta(seconds=120))
async def upsert_vote(parsed: ParsedVoteDto) -> UpsertOutcome:
    session_maker = get_session_maker()
    async with session_maker() as session:
        existing = (
            await session.execute(select(BundestagVote).where(BundestagVote.source_url == parsed.source_url))
        ).scalar_one_or_none()
        if existing is None:
            vote = BundestagVote(
                vote_date=datetime.date.fromisoformat(parsed.vote_date),
                title=parsed.title,
                source_url=parsed.source_url,
            )
            session.add(vote)
            await session.flush()
            vote_id, is_new = vote.id, True
        else:
            existing.title = parsed.title
            existing.updated_at = utc_now_naive()
            session.add(existing)
            vote_id, is_new = existing.id, False

        await session.execute(delete(BundestagVoteCast).where(BundestagVoteCast.vote_id == vote_id))
        seen: set[tuple[str, str | None]] = set()
        inserts: list[BundestagVoteCast] = []
        for cast in parsed.casts:
            key = (cast.mp_name, cast.faction)
            if key in seen:
                continue
            seen.add(key)
            inserts.append(
                BundestagVoteCast(
                    vote_id=vote_id,
                    mp_name=cast.mp_name,
                    name_normalized=cast.name_normalized,
                    faction=cast.faction,
                    vote=cast.vote,
                )
            )
        session.add_all(inserts)
        await session.commit()
        return UpsertOutcome(vote_id=vote_id, is_new=is_new, casts_upserted=len(inserts))


@workflows.activity(start_to_close_timeout=timedelta(seconds=30), retry_policy_max_attempts=1)
async def start_run() -> str:
    session_maker = get_session_maker()
    async with session_maker() as session:
        run = BundestagIngestRun()
        session.add(run)
        await session.commit()
        return run.id


@workflows.activity(start_to_close_timeout=timedelta(seconds=30), retry_policy_max_attempts=1)
async def finish_run(
    run_id: str,
    status: str,
    listings_found: int,
    votes_new: int,
    casts_upserted: int,
    error: str | None,
) -> None:
    session_maker = get_session_maker()
    async with session_maker() as session:
        run = await session.get(BundestagIngestRun, run_id)
        if run is None:
            return
        run.status = status
        run.finished_at = utc_now_naive()
        run.votes_found = listings_found
        run.votes_new = votes_new
        run.casts_upserted = casts_upserted
        run.error = error
        session.add(run)
        await session.commit()


@workflows.activity(start_to_close_timeout=timedelta(seconds=60))
async def probe_abgeordnetenwatch() -> AwProbeResult:
    """Verifizierungs-Diagnose: je ein Datensatz aus votes und polls, keine Annahmen."""

    result = AwProbeResult()
    try:
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            votes = await client.get("https://api.abgeordnetenwatch.de/api/v2/votes?limit=1")
            result.votes_sample = votes.json() if votes.status_code == 200 else {"status_code": votes.status_code}
            polls = await client.get("https://api.abgeordnetenwatch.de/api/v2/polls?limit=1")
            result.polls_sample = polls.json() if polls.status_code == 200 else {"status_code": polls.status_code}
    except Exception as error:
        result.error = f"{type(error).__name__}: {error}"
    return result


@workflows.activity(start_to_close_timeout=timedelta(seconds=30))
async def count_votes() -> int:
    session_maker = get_session_maker()
    async with session_maker() as session:
        return int((await session.execute(select(func.count()).select_from(BundestagVote))).scalar_one())


@workflows.workflow.define(name="ingest_bundestag_votes")
class IngestBundestagVotes:
    @workflows.workflow.entrypoint
    async def run(self, data: IngestInput) -> IngestOutput:
        run_id = await start_run()
        try:
            listings: list[ListingEntryDto] = await fetch_listing_page(None)
            if data.backfill:
                for page in range(2, MAX_BACKFILL_PAGES + 1):
                    try:
                        more = await fetch_listing_page(page)
                    except Exception:
                        break
                    if not more:
                        break
                    listings.extend(more)
            listings = listings[: max(0, data.max_docs)]

            outcomes: list[ParseOutcome] = await workflows.execute_activities_in_parallel(
                activity=download_and_parse,
                items=listings,
                max_concurrent_scheduled_tasks=10,
            )
            parse_errors = [
                f"{outcome.source_url}: {outcome.error}" for outcome in outcomes if outcome.error is not None
            ]
            parsed_ok = [outcome for outcome in outcomes if outcome.parsed is not None]

            if not listings or len(parsed_ok) / len(listings) < 1 - SYSTEMATIC_FAILURE_RATIO:
                raise workflows.WorkflowError(
                    "systematic parse failure: "
                    f"{len(parse_errors)}/{len(listings)} listings failed; "
                    f"the source layout has likely changed. first errors: {parse_errors[:3]}"
                )

            votes_new = 0
            casts_upserted = 0
            if not data.dry_run:
                upserts: list[UpsertOutcome] = await workflows.execute_activities_in_parallel(
                    activity=upsert_vote,
                    items=[outcome.parsed for outcome in parsed_ok],
                    max_concurrent_scheduled_tasks=10,
                )
                votes_new = sum(1 for upsert in upserts if upsert.is_new)
                casts_upserted = sum(upsert.casts_upserted for upsert in upserts)

            aw_probe = await probe_abgeordnetenwatch() if data.aw_probe else None
            await finish_run(
                run_id=run_id,
                status="success",
                listings_found=len(listings),
                votes_new=votes_new,
                casts_upserted=casts_upserted,
                error="; ".join(parse_errors[:3]) or None,
            )
            return IngestOutput(
                run_id=run_id,
                dry_run=data.dry_run,
                listings_found=len(listings),
                parsed_ok=len(parsed_ok),
                parse_errors=parse_errors,
                votes_new=votes_new,
                casts_upserted=casts_upserted,
                aw_probe=aw_probe,
            )
        except Exception as error:
            await finish_run(
                run_id=run_id,
                status="failed",
                listings_found=0,
                votes_new=0,
                casts_upserted=0,
                error=f"{type(error).__name__}: {error}",
            )
            raise
