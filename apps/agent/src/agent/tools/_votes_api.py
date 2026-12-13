"""Gemeinsamer HTTP-Zugriff der Abfrage-API-Tools (privater Helfer, wird nicht als Tool geladen)."""

from typing import Any

import httpx
from env.bundestag import env


class VotesApiError(RuntimeError):
    """Die Abfrage-API ist nicht erreichbar, falsch konfiguriert oder antwortet mit einem Fehler."""


async def _get(path: str, params: dict[str, str] | None = None) -> dict[str, Any]:
    base_url = env.bundestag_api_base_url.strip().rstrip("/")
    if not base_url:
        raise VotesApiError(
            "BUNDESTAG_API_BASE_URL ist nicht gesetzt; die Abfrage-API ist nicht erreichbar."
        )
    headers: dict[str, str] = {}
    if env.bundestag_api_token:
        headers["X-API-Token"] = env.bundestag_api_token
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(f"{base_url}{path}", params=params, headers=headers)
    except httpx.HTTPError as error:
        raise VotesApiError(f"Abfrage-API nicht erreichbar: {type(error).__name__}: {error}") from error
    if response.status_code in (401, 503):
        raise VotesApiError(
            f"Abfrage-API lehnt ab ({response.status_code}): Token fehlt oder ist ungültig konfiguriert."
        )
    response.raise_for_status()
    return response.json()
