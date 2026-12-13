from datetime import date

import pytest

from bundestag.listing import ParseListingError, parse_date_german, parse_listing_html


def _entry(title: str, day: str, month: str, year: str, url: str) -> str:
    return (
        f'<td>{day}. {month} {year}</td><td>{title}</td>'
        f'<a href="{url}">XLSX-Version zum Herunterladen</a>'
    )


def test_parse_date_german() -> None:
    assert parse_date_german("9. Dezember 2026") == date(2026, 12, 9)
    assert parse_date_german("27. November 2026 ") == date(2026, 11, 27)
    assert parse_date_german("kein Datum") is None


def test_parses_entries_with_date_and_title() -> None:
    html = (
        "<table>"
        + _entry("Haushaltsgesetz 2027", "27", "November", "2026", "/resource/blob/123/data.xlsx")
        + _entry("Organspende: Widerspruchsregelung (3. Lesung)", "9", "Dezember", "2026", "/resource/blob/456/data.xlsx")
        + "</table>"
    )
    entries = parse_listing_html(html)
    assert len(entries) == 2
    assert entries[0].title == "Haushaltsgesetz 2027"
    assert entries[0].vote_date == date(2026, 11, 27)
    assert entries[0].xlsx_url == "https://www.bundestag.de/resource/blob/123/data.xlsx"


def test_deduplicates_urls() -> None:
    html = _entry("Titel", "1", "Februar", "2026", "/resource/blob/1/data.xlsx") * 2
    assert len(parse_listing_html(html)) == 1


def test_empty_html_fails_loudly() -> None:
    with pytest.raises(ParseListingError) as error:
        parse_listing_html("  ")
    assert error.value.diagnostics["html_length"] == 0


def test_structural_change_fails_with_diagnostics() -> None:
    with pytest.raises(ParseListingError) as error:
        parse_listing_html("<html><body><p>Seite umgebaut</p></body></html>")
    assert "no XLSX listing entries" in str(error.value)
    assert error.value.diagnostics["page_title"] is None
    assert error.value.diagnostics["xlsx_href_count"] == 0
