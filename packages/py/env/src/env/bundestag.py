"""Einstellungen für die Bundestag-Abfrage-API."""

from typing import Annotated

from env._base import BaseEnv
from env._mistral_secrets import WorkspaceSecret


class Env(BaseEnv):
    # Sichert die schreibgeschützte Abfrage-API; als Workspace-Secret BUNDESTAG_API_TOKEN gesetzt.
    bundestag_api_token: Annotated[str, WorkspaceSecret()] = ""
    # API-Basispfad der Abfrage-Endpunkte (für den Agenten relevant; hier nur deklariert).
    bundestag_api_base_url: str = ""


env = Env()
