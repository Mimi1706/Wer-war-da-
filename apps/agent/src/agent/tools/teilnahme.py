"""Zählt die Teilnahme einer Person an namentlichen Abstimmungen in einem Zeitraum."""

from typing import Any

import mistralai.agents as agents

from ._votes_api import _get

tool_description = (
    "Zählt, wie oft eine Person an namentlichen Abstimmungen im Zeitraum teilgenommen hat, mit "
    "Aufschlüsselung des Stimmverhaltens (ja/nein/Enthaltung/ungültig/nicht abgegeben) und Liste "
    "der einzelnen Abstimmungen. Beachte das 'status'-Feld der Antwort: 'ambiguous' heißt, mehrere "
    "Personen passen - stelle eine Rückfrage mit den gelieferten Treffern. 'not_found' heißt, die "
    "Person ist nicht in den Daten - melde das ausdrücklich, behaupte niemals 0 Teilnahmen. "
    "'votes_in_period' ist die Zählgrundlage: Anzahl aller namentlichen Abstimmungen im Zeitraum, "
    "immer mit angeben."
)


@agents.tool(name="teilnahme", description=tool_description)
async def tool(name: str, von: str | None = None, bis: str | None = None) -> dict[str, Any]:
    """Teilnahme einer Person an namentlichen Abstimmungen; von/bis als ISO-Datum (JJJJ-MM-TT)."""
    params: dict[str, str] = {"name": name}
    if von:
        params["from"] = von
    if bis:
        params["to"] = bis
    return await _get("/attendance", params=params)
