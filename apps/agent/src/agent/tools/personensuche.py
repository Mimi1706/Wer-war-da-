"""Sucht Personen in den namentlichen Abstimmungen über normalisierte Namen."""

from typing import Any

import mistralai.agents as agents

from ._votes_api import _get

tool_description = (
    "Sucht Personen (Abgeordnete) in den namentlichen Abstimmungen nach Namen und liefert die "
    "konkret in den Daten vorhandenen Schreibweisen mit Fraktion und Anzahl der Stimmabgaben. "
    "Bei mehreren Treffern oder unsicherer Schreibweise: die Treffer dem Nutzer zeigen und "
    "nachfragen, welche Person gemeint ist. Wähle niemals selbst stillschweigend eine Person aus "
    "und rate keine Namensschreibweise."
)


@agents.tool(name="personensuche", description=tool_description)
async def tool(query: str, limit: int = 10) -> dict[str, Any]:
    """Personensuche: Treffer (Name, Fraktion, Stimmanzahl, Zeitraum) für einen Namens-Query."""
    return await _get("/persons", params={"q": query, "limit": str(max(1, min(limit, 25)))})
