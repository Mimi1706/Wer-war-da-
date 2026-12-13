"""Parsen der Listenseite „Namenslisten der Abstimmungen" (bundestag.de).

Die Seite lädt ihre Einträge dynamisch nach; der Parser liest die serverseitig
gelieferte Struktur aus und schlägt laut fehl, wenn sie nichts Verwertbares enthält.
Er rat nichts: Fehlt der Kontext (Titel, Datum), wird der Eintrag verworfen und
gezählt, damit die Logs die echte Struktur zeigen.
"""

import re
from dataclasses import dataclass
from datetime import date

_MONTHS = {
    "januar": 1,
    "februar": 2,
    "märz": 3,
    "maerz": 3,
    "april": 4,
    "mai": 5,
    "juni": 6,
    "juli": 7,
    "august": 8,
    "september": 9,
    "oktober": 10,
    "november": 11,
    "dezember": 12,
}

_DATE_PATTERN = re.compile(r"(\d{1,2})\.\s*([A-Za-zäöüÄÖÜ]+)\s*(\d{4})")
_XLSX_HREF = re.compile(r"""href=["']([^"']*\.xlsx(?:\?[^"']*)?)["']""", re.IGNORECASE)
_TITLE_TAG = re.compile(r"<title>(.*?)</title>", re.IGNORECASE | re.DOTALL)


class ParseListingError(Exception):
    """Die Listenseite enthält keine verwertbaren XLSX-Links."""

    def __init__(self, message: str, diagnostics: dict[str, object] | None = None) -> None:
        super().__init__(message)
        self.diagnostics = diagnostics or {}


@dataclass(frozen=True)
class ListingEntry:
    title: str
    vote_date: date
    xlsx_url: str


def parse_date_german(text: str) -> date | None:
    """„9. Dezember 2026" bzw. „9. Dezember 2026 " -> date; sonst None."""
    match = _DATE_PATTERN.search(text)
    if not match:
        return None
    day, month_name, year = match.groups()
    month = _MONTHS.get(month_name.strip().lower())
    if month is None:
        return None
    try:
        return date(int(year), month, int(day))
    except ValueError:
        return None


def _absolute_url(href: str, base_url: str) -> str:
    if href.startswith("http://") or href.startswith("https://"):
        return href
    if href.startswith("/"):
        root = base_url.split("/", 3)
        return f"{root[0]}//{root[2]}{href}" if len(root) > 2 else href
    return href


def _row_text_around(html: str, position: int, window: int = 1200) -> str:
    start = max(0, position - window)
    end = min(len(html), position + window)
    return re.sub(r"<[^>]+>", "\n", html[start:end])


def parse_listing_html(html: str, base_url: str = "https://www.bundestag.de") -> list[ListingEntry]:
    """Extrahiert Einträge mit XLSX-Link, Titel und Datum aus dem HTML der Listenseite.

    Wirft ``ParseListingError`` mit Diagnosen, wenn kein Eintrag extrahiert werden kann.
    """
    if not html or not html.strip():
        raise ParseListingError("listing html is empty", {"html_length": 0})

    entries: list[ListingEntry] = []
    seen: set[str] = set()
    skipped_no_date = 0
    for match in _XLSX_HREF.finditer(html):
        href = match.group(1).replace("&amp;", "&")
        absolute = _absolute_url(href, base_url)
        if absolute in seen:
            continue
        seen.add(absolute)
        context = _row_text_around(html, match.start())
        vote_date = parse_date_german(context)
        if vote_date is None:
            skipped_no_date += 1
            continue
        title = _extract_title(context)
        if not title:
            skipped_no_date += 1
            continue
        entries.append(ListingEntry(title=title, vote_date=vote_date, xlsx_url=absolute))

    if not entries:
        title_match = _TITLE_TAG.search(html)
        raise ParseListingError(
            "no XLSX listing entries found in the served HTML; the page structure "
            "changed or the list is rendered entirely client-side",
            {
                "html_length": len(html),
                "page_title": title_match.group(1).strip() if title_match else None,
                "xlsx_href_count": len(_XLSX_HREF.findall(html)),
                "entries_without_date_or_title": skipped_no_date,
                "has_ajax_hints": "ajax" in html.lower() or "data-drupal" in html.lower(),
            },
        )
    return entries


def _extract_title(context_text: str) -> str:
    lines = [line.strip() for line in context_text.splitlines() if line.strip()]
    for line in lines:
        if parse_date_german(line):
            continue
        lowered = line.lower()
        if any(token in lowered for token in ("xlsx", "pdf", "download", "dokumenttyp", "veröffentlichung")):
            continue
        if 3 <= len(line) <= 400:
            return line
    return ""
