"""Token-Pflicht der Daten-API: konfigurierter Workspace-Secret-Token, Header ``X-API-Token``."""

from typing import Annotated

from env.bundestag import env as bundestag_env
from fastapi import Header, HTTPException


async def require_token(x_api_token: Annotated[str | None, Header(alias="X-API-Token")] = None) -> None:
    configured = bundestag_env.bundestag_api_token
    if not configured:
        raise HTTPException(status_code=503, detail="API token is not configured on the server")
    if x_api_token != configured:
        raise HTTPException(status_code=401, detail="invalid or missing X-API-Token header")
