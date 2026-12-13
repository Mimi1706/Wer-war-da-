"""Parsen der XLSX-Namenslisten namentlicher Abstimmungen des Bundestags.

Das genaue Layout der Listen ist zur Entwicklungszeit nicht verifiziert. Der Parser
prüft deshalb zwei plausible Layouts (Langform: eine Zeile pro Abgeordnetem mit
Stimmspalte; Breitform: Stimmspalten ja/nein/Enthaltung/ungültig/nicht abgegeben)
gegen die tatsächlichen Kopfzeilen und wirft ``BundestagParseError`` mit den vorgefundenen
Spaltenüberschriften, wenn keines passt. So verrät der erste Live-Lauf die echte Struktur
in den Logs, ohne dass ein falsches Format stillschweigend falsche Daten erzeugt.
"""

import io
from dataclasses import dataclass, field
from datetime import date, datetime

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

VOTE_VALUES = ("ja", "nein", "enthaltung", "ungueltig", "nicht_abgegeben")
_VOTE_TOKENS: dict[str, str] = {
    "ja": "ja",
    "nein": "nein",
    "enthaltung": "enthaltung",
    "enthalten": "enthaltung",
    "ungueltig": "ungueltig",
    "ungültig": "ungueltig",
    "nicht abgegeben": "nicht_abgegeben",
    "nichtabgegeben": "nicht_abgegeben",
}
# Tokens, die eine Stimmspalte in einer Kopfzeile kennzeichnen (Langform-Layout).
_VOTE_COLUMN_TOKENS = ("stimme", "stimmabgabe", "abstimmungsverhalten", "vote")
_NAME_TOKENS = ("nachname", "vorname", "name", "zuname")
_FACTION_TOKENS = ("fraktion", "partei", "gruppe")


class BundestagParseError(Exception):
    """Die XLSX-Datei passt in kein bekanntes Layout; Diagnosen liegen bei."""

    def __init__(self, message: str, diagnostics: dict[str, object] | None = None) -> None:
        super().__init__(message)
        self.diagnostics = diagnostics or {}


@dataclass(frozen=True)
class VoteCast:
    mp_name: str
    name_normalized: str
    faction: str | None
    vote: str


@dataclass(frozen=True)
class ParsedVote:
    title: str
    vote_date: date
    source_url: str
    casts: list[VoteCast] = field(default_factory=list)


def _cell_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value).strip()


def _find_header_row(rows: list[list[str]]) -> tuple[int, list[str]] | None:
    for index, row in enumerate(rows[:25]):
        lowered = [cell.lower() for cell in row]
        has_name = any(any(token in cell for token in _NAME_TOKENS) for cell in lowered if cell)
        has_vote = any(_is_vote_column_header(cell) for cell in lowered if cell)
        if has_name and has_vote:
            return index, row
    return None


def _vote_token(cell: str) -> str | None:
    """Exakter Stimmspalten-Header (Breitform) oder exakter Stimmswert; kein Substring-Raten."""
    return _VOTE_TOKENS.get(cell.strip().lower())


def _is_vote_column_header(cell: str) -> bool:
    lowered = cell.strip().lower()
    return lowered in _VOTE_TOKENS or any(token in lowered for token in _VOTE_COLUMN_TOKENS)


def _parse_long_layout(
    rows: list[list[str]],
    header: list[str],
    header_index: int,
    normalize_name,
) -> list[VoteCast]:
    name_columns = [
        index
        for index, cell in enumerate(header)
        if any(token in cell.lower() for token in _NAME_TOKENS)
    ]
    vote_column = next(
        (index for index, cell in enumerate(header) if _is_vote_column_header(cell)),
        None,
    )
    if vote_column is None:
        raise BundestagParseError("long layout requires a vote column", {"header": header})
    faction_column = next(
        (index for index, cell in enumerate(header) if any(token in cell.lower() for token in _FACTION_TOKENS)),
        None,
    )
    casts: list[VoteCast] = []
    for row in rows[header_index + 1 :]:
        name = " ".join(part for index, part in enumerate(row) if index in name_columns and part).strip()
        if not name:
            continue
        vote = _vote_token(row[vote_column] if vote_column < len(row) else "")
        if vote is None:
            continue
        faction = row[faction_column] if faction_column is not None and faction_column < len(row) else ""
        casts.append(
            VoteCast(
                mp_name=name,
                name_normalized=normalize_name(name),
                faction=faction or None,
                vote=vote,
            )
        )
    return casts


def _parse_wide_layout(
    rows: list[list[str]],
    header: list[str],
    header_index: int,
    normalize_name,
) -> list[VoteCast]:
    vote_columns = {index: _vote_token(cell) for index, cell in enumerate(header) if _vote_token(cell)}
    if not vote_columns:
        raise BundestagParseError("wide layout requires vote columns", {"header": header})
    name_columns = [
        index
        for index, cell in enumerate(header)
        if any(token in cell.lower() for token in _NAME_TOKENS)
    ]
    faction_column = next(
        (index for index, cell in enumerate(header) if any(token in cell.lower() for token in _FACTION_TOKENS)),
        None,
    )
    casts: list[VoteCast] = []
    for row in rows[header_index + 1 :]:
        name = " ".join(part for index, part in enumerate(row) if index in name_columns and part).strip()
        if not name:
            continue
        chosen: str | None = None
        markers = 0
        for index, value in vote_columns.items():
            cell = row[index] if index < len(row) else ""
            if cell.strip():
                chosen = value
                markers += 1
        if chosen is None or markers > 1:
            continue
        faction = row[faction_column] if faction_column is not None and faction_column < len(row) else ""
        casts.append(
            VoteCast(
                mp_name=name,
                name_normalized=normalize_name(name),
                faction=faction or None,
                vote=chosen,
            )
        )
    return casts


def parse_vote_xlsx(
    content: bytes,
    *,
    title: str,
    vote_date: date,
    source_url: str,
    normalize_name,
) -> ParsedVote:
    """Parst eine XLSX-Namensliste; wirft ``BundestagParseError`` mit Diagnosen."""
    try:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as error:
        raise BundestagParseError(
            f"not a readable XLSX file: {error}",
            {"source_url": source_url, "content_bytes": len(content)},
        ) from error

    diagnostics: dict[str, object] = {"source_url": source_url, "sheets": []}
    for sheet in workbook.worksheets:
        rows: list[list[str]] = []
        for row in sheet.iter_rows(values_only=True):
            rows.append([_cell_text(cell) for cell in row])
        header_match = _find_header_row(rows)
        sheet_diagnostic: dict[str, object] = {"sheet": sheet.title, "rows": len(rows)}
        if rows:
            sheet_diagnostic["first_row"] = rows[0][: min(len(rows[0]), 15)]
        if header_match:
            header_index, header = header_match
            sheet_diagnostic["header"] = header[: min(len(header), 15)]
            try:
                casts = _parse_long_layout(rows, header, header_index, normalize_name)
                if casts:
                    workbook.close()
                    return ParsedVote(title=title, vote_date=vote_date, source_url=source_url, casts=casts)
                casts = _parse_wide_layout(rows, header, header_index, normalize_name)
                if casts:
                    workbook.close()
                    return ParsedVote(title=title, vote_date=vote_date, source_url=source_url, casts=casts)
                sheet_diagnostic["error"] = "layout matched header but produced no casts"
            except BundestagParseError as error:
                sheet_diagnostic["error"] = str(error)
        diagnostics["sheets"] = [*diagnostics.get("sheets", []), sheet_diagnostic]  # type: ignore[assignment]
    workbook.close()
    raise BundestagParseError(
        "no known XLSX layout matched; see diagnostics for the actual headers",
        diagnostics,
    )


def column_letter(index: int) -> str:
    return get_column_letter(index + 1)
