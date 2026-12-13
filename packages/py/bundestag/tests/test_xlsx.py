import io
from datetime import date

import pytest
from openpyxl import Workbook

from bundestag.normalize import normalize_name
from bundestag.xlsx import BundestagParseError, parse_vote_xlsx

TITLE = "Haushaltsgesetz 2027"
VOTE_DATE = date(2026, 11, 27)
SOURCE = "https://www.bundestag.de/resource/blob/1/data.xlsx"


def _workbook_bytes(rows: list[list[object]]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_parses_long_layout() -> None:
    content = _workbook_bytes(
        [
            ["Nr", "Vorname", "Nachname", "Fraktion", "Stimme"],
            [1, "Anna", "Müller", "CDU/CSU", "ja"],
            [2, "Jürgen", "Gröbmeier", "SPD", "Enthaltung"],
            [3, "Petra", "Schmidt", "Die Linke", "Ungültig"],
            [4, "Max", "Weber", "Bündnis 90/Die Grünen", "Nein"],
            [5, "Lena", "Fischer", "FDP", "nicht abgegeben"],
        ]
    )
    parsed = parse_vote_xlsx(content, title=TITLE, vote_date=VOTE_DATE, source_url=SOURCE, normalize_name=normalize_name)
    assert parsed.title == TITLE
    assert parsed.vote_date == VOTE_DATE
    votes = {cast.mp_name: cast.vote for cast in parsed.casts}
    assert votes == {
        "Anna Müller": "ja",
        "Jürgen Gröbmeier": "enthaltung",
        "Petra Schmidt": "ungueltig",
        "Max Weber": "nein",
        "Lena Fischer": "nicht_abgegeben",
    }
    assert parsed.casts[0].name_normalized == "anna muller"
    assert parsed.casts[0].faction == "CDU/CSU"


def test_parses_wide_layout() -> None:
    content = _workbook_bytes(
        [
            ["Nr", "Name", "Fraktion", "ja", "nein", "Enthaltung", "ungültig", "nicht abgegeben"],
            [1, "Anna Müller", "CDU/CSU", "X", "", "", "", ""],
            [2, "Jürgen Gröbmeier", "SPD", "", "", "X", "", ""],
        ]
    )
    parsed = parse_vote_xlsx(content, title=TITLE, vote_date=VOTE_DATE, source_url=SOURCE, normalize_name=normalize_name)
    assert {cast.mp_name: cast.vote for cast in parsed.casts} == {
        "Anna Müller": "ja",
        "Jürgen Gröbmeier": "enthaltung",
    }


def test_unknown_layout_fails_with_diagnostics() -> None:
    content = _workbook_bytes([["Spalte A", "Spalte B"], ["x", "y"]])
    with pytest.raises(BundestagParseError) as error:
        parse_vote_xlsx(content, title=TITLE, vote_date=VOTE_DATE, source_url=SOURCE, normalize_name=normalize_name)
    diagnostics = error.value.diagnostics
    assert diagnostics["source_url"] == SOURCE
    assert diagnostics["sheets"][0]["first_row"] == ["Spalte A", "Spalte B"]


def test_not_an_xlsx_fails_loudly() -> None:
    with pytest.raises(BundestagParseError) as error:
        parse_vote_xlsx(b"not an xlsx", title=TITLE, vote_date=VOTE_DATE, source_url=SOURCE, normalize_name=normalize_name)
    assert "not a readable XLSX" in str(error.value)


def test_rows_without_name_or_vote_are_skipped() -> None:
    content = _workbook_bytes(
        [
            ["Vorname", "Nachname", "Fraktion", "Stimme"],
            ["Anna", "Müller", "CDU/CSU", "ja"],
            ["", "", "", "ja"],
            ["Peter", "Fehlt", "SPD", ""],
        ]
    )
    parsed = parse_vote_xlsx(content, title=TITLE, vote_date=VOTE_DATE, source_url=SOURCE, normalize_name=normalize_name)
    assert [cast.mp_name for cast in parsed.casts] == ["Anna Müller"]
