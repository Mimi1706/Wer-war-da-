"""Versionierte Daten-Routen: jede Route verlangt den ``X-API-Token``-Header.

Die Pflicht gilt kaskadierend für das gesamte Paket; die Module selbst deklarieren sie nicht
erneut. Kein konfigurierter Token ist ein Konfigurationsfehler (503), ein falscher ein 401 –
siehe ``_token.require_token``.
"""

from fastapi import params

from api.routers.api.v1._token import require_token

segment = "v1"

dependencies: tuple[params.Depends, ...] = (params.Depends(require_token),)
