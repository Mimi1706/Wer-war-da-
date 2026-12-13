"""Liefert den Datenstand der Bundestag-Abstimmungsdaten (Umfang, letzter Ingest)."""

from typing import Any

import mistralai.agents as agents

from ._votes_api import _get

tool_description = (
    "Datenstand der Abstimmungsdaten: Anzahl der namentlichen Abstimmungen und der einzelnen "
    "Stimmabgaben, erster und letzter Abstimmungstermin, Zeitpunkt des letzten erfolgreichen "
    "Datenimports. Rufe dies auf, bevor du einen Zeitraum beantwortest, um sicherzustellen, dass "
    "die Daten den Zeitraum überhaupt abdecken. Deckt die Daten den gefragten Zeitraum nicht ab, "
    "sage das offen - erfinde oder schätze nichts."
)


@agents.tool(name="datenstand", description=tool_description)
async def tool() -> dict[str, Any]:
    """Datenstand der Abstimmungsdaten: Anzahl Abstimmungen und Stimmabgaben, Zeitraum, letzter Import."""
    return await _get("/data-stand")
