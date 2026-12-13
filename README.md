# Wer-war-da-

Konversationeller Datenanalyse-Agent für namentliche Abstimmungen des Deutschen Bundestags
(21. Wahlperiode). Du stellst Fragen wie „Wie oft hat Abgeordnete XY im Januar 2025 an namentlichen
Abstimmungen teilgenommen?" und bekommst eine belegte, berechnete Antwort – niemals erfundene Werte.

## Aufbau (Mistral App: `api` + `worker` + `agent` + `postgres`)

- **`apps/worker`** – Ingestion-Workflow `ingest_bundestag_votes`: lädt die XLSX-Namenslisten der
  namentlichen Abstimmungen von [bundestag.de](https://www.bundestag.de/parlament/plenum/abstimmung/liste),
  parst sie und upsertet sie in Postgres. Läuft auf Zeitplan; jeder Lauf landet im Ingest-Log
  („Datenstand"). Fehlgeschlagene Einzeldateien werden gesammelt gemeldet; eine systematische
  Parse-Fehlerquote lässt den Lauf sichtbar fehlschlagen, statt leere Daten still zu schreiben.
- **`apps/api`** – schreibgeschützte Abfrage-API unter `/api/v1` (Token-Pflicht via `X-API-Token`):
  - `GET /api/v1/data-stand` – Umfang, Zeitraum, letzter erfolgreicher Import
  - `GET /api/v1/persons?q=...` – Personensuche über normalisierte Namen
  - `GET /api/v1/attendance?name=...&from=...&to=...` – Teilnahmezählung mit Aufschlüsselung
    (ja/nein/Enthaltung/ungültig/nicht abgegeben); Mehrdeutigkeiten als `status: "ambiguous"`
    mit den konkreten Treffern, fehlende Personen als `status: "not_found"`
- **`apps/agent`** – Agent „Wer war da" (Agents SDK): beantwortet Fragen konversationell. Verbindliche
  Regeln in `apps/agent/src/agent/instructions.md`: Rückfrage bei Doppelnamen, explizite Meldung, wenn
  eine Person nicht gefunden wurde, und keine erfundenen Werte – jede Zahl stammt aus der API.
- **`packages/py/bundestag`** – geteilter Parser (XLSX-Layouts, Listenseite, Namensnormalisierung).
- **`packages/py/db`** – SQLModel-Modelle (`bundestag_votes`, `bundestag_vote_casts`,
  `bundestag_ingest_runs`) plus Alembic-Migration `bundestag_0001`.

## Konfiguration

| Variable | Wo | Bedeutung |
| --- | --- | --- |
| `BUNDESTAG_API_TOKEN` | Workspace-Secret (Studio) | sichert die Abfrage-API; App **und** Agent brauchen ihn |
| `BUNDESTAG_API_BASE_URL` | App-Umgebung (Agent) | öffentliche Basis-URL der App-API, z. B. `https://<app>.mistral.app/api/v1` |

Ohne gesetzten Token antwortet die API mit 503 statt offen zu helfen.

## Lokale Entwicklung

```bash
bash tools/install.sh          # Abhängigkeiten
bash tools/uv.sh sync --all-packages
bash tools/uv.sh run --all-packages pytest packages/py/bundestag/tests apps/api/tests -q
bunx nx run worker:semgrep     # Workflow-Regeln
bunx nx run agent:typecheck
```

Die Datenbank-Tests brauchen laufendes Docker (Postgres); ohne Docker laufen alle Parser-,
API- und Agent-Tests. Die Ingestion-Workflow-Tests brauchen `MISTRAL_API_KEY` im App-Root-`.env`
und laufen erst sinnvoll gegen die Platform nach dem Deployment.

## Bekannte Grenzen

- Die Listenseite von bundestag.de rendert teils dynamisch. Der Parser liest die serverseitig
  gelieferte Struktur und schlägt mit Diagnosen fehl, wenn sie sich ändert – der erste Live-Lauf
  zeigt in den Logs, ob das Format im Detail abgedeckt ist.
- Die Gegenprobe über die abgeordnetenwatch-API (Vote-Entität: yes/no/abstain/no_show) ist als
  `aw_probe`-Diagnose im Workflow verbaut und wird beim ersten Live-Lauf gegen die echte API
  verifiziert, bevor daraus harte Validierungen werden.
- Namentliche Abstimmungen decken nur protokollierte Einzelabstimmungen ab – der Agent nennt
  immer die Zählgrundlage.
