# Entwicklung

Alles, was man braucht, um am Pflegezentren-Finder zu arbeiten: wie das Repo
aufgebaut ist, wie man die Anwendung lokal startet und wie getestet wird. Die
bildliche Übersicht steht im [README](../README.md).

## Projektstruktur

```
PL2-HFH/
├── app/                        # FastAPI-Anwendung (Python-Package "app")
│   ├── main.py                 # Einstiegspunkt, Startup/Lifespan, Routing, Middleware-Reihenfolge
│   ├── config.py                # Einstellungen aus Umgebungsvariablen (.env)
│   ├── database.py              # PostgreSQL-Engine und SQLAlchemy-Sessions
│   ├── models.py                 # ORM-Modelle Center, Service und Zuordnung
│   ├── schemas.py                # Pydantic-Response-Schemas
│   ├── security.py               # Security-Header-Middleware
│   ├── auth.py                   # OIDC-Login (Keycloak), Login-Pflicht-Middleware
│   ├── gunicorn_worker.py        # Proxy-Header-fähiger Uvicorn-Worker (siehe auth.py)
│   ├── routers/centers.py        # Suche/Filter, Anlegen/Ändern, Deaktivieren
│   ├── routers/mail.py           # AP5: /api/mail/prepare, /api/mail/handoff, /api/mail-history
│   ├── mail_service.py           # AP5: Adressen aus der DB, BCC-Aufteilung, mailto:-Link
│   ├── mail_models.py            # AP5: Tabelle mail_history (+ sicheres Anlegen beim Start)
│   ├── mail_schemas.py           # AP5: Pydantic-Schemas der Mail-API
│   ├── data/pflegestellen.csv    # versionierter Ausgangs-/Demo-Datensatz
│   ├── templates/index.html      # Oberfläche (Übersicht, Einrichtungen, Datenpflege, E-Mail, Historie)
│   ├── static/css/style.css      # Design aus dem früheren Entwurf frontend/
│   ├── static/js/main.js         # Ansichten, Suche, Auswahl, Datenpflege, mailto-Pakete
│   ├── Dockerfile
│   └── requirements.txt
├── keycloak/realm-export.json    # Realm/Client/Rollen/Sicherheit, Import nur beim ersten Start
├── keycloak/configure.sh         # dieselben Einstellungen für einen bestehenden Realm (kcadm.sh)
├── nginx/
│   ├── nginx.conf
│   ├── templates/sites/default.conf.template  # TLS, Reverse Proxy, Rate-Limit, /idp/ - Hostname per ${PUBLIC_HOST}
│   ├── conf.d/security-headers.inc  # Basis-Sicherheitsheader (per include)
│   ├── acme-challenge/           # Webroot fuer certbot (Inhalt nicht im Git)
│   └── README.md                 # nginx bildlich erklaert (Technik: docs/NGINX.md)
├── scripts/generate_dev_cert.sh  # Self-signed Zertifikat für lokale Tests
├── scripts/certbot-deploy-hook.sh # certbot: Zertifikat kopieren + nginx neu laden
├── tests/                        # Pytest (API, Auth-Middleware, Fail-Fast-Checks)
├── e2e/                          # Playwright-E2E-Tests (Browser), eigene Test-DB per Docker
├── .github/workflows/deploy.yml  # CI: Lint + Tests -> Image-Build -> INT (jeder PR) -> PROD (Merge)
├── .github/workflows/deploy-server.yml  # Deploy-Schritte per SSH, gemeinsam für INT und PROD
├── .github/workflows/playwright.yml # CI: E2E-Tests mit Playwright
├── .github/workflows/uptime.yml  # tägliche Prüfung von außen (INT + PROD)
├── docker-compose.yml
├── pyproject.toml                # ruff/pytest-Konfiguration
├── requirements-dev.txt
├── requirements-e2e.txt          # zusätzlich für E2E: playwright, pytest-playwright, pytest-html
├── .env.example
├── docs/                         # Technik: ARCHITEKTUR, ENTWICKLUNG, APP, KEYCLOAK, NGINX, BETRIEB, ...
├── docs/BETRIEB.md               # INT/PROD: Ablauf, Einrichtung HFH-Server, Runbook
└── docs/ROADMAP.md               # Umgesetzter Stand / nächste Schritte
```

## Lokal starten

Da Login jetzt erzwungen wird ([Sicherheitskonzept](ARCHITEKTUR.md#sicherheitskonzept)), braucht der vollständige Start
Keycloak *vor* der App. Server-Variante: [BETRIEB.md](BETRIEB.md#server-inbetriebnahme).

**A) Vollständig, mit Login (entspricht dem Zielsetup):**

```bash
cp .env.example .env
# In .env setzen: SECRET_KEY, APP_DB_PASSWORD,
# KEYCLOAK_ADMIN_PASSWORD, KEYCLOAK_DB_PASSWORD
# (je: openssl rand -base64 32), ausserdem fuer lokal:
#   APP_PUBLIC_URL=https://localhost
#   KC_HOSTNAME=https://localhost/idp
#   KC_COMMAND=start-dev
#   OIDC_ISSUER=https://localhost/idp/realms/hfh-pflege
#   ALLOWED_ORIGINS=https://localhost
./scripts/generate_dev_cert.sh          # einmalig, selbstsigniertes Dev-Zertifikat

docker compose --profile sso up -d keycloak   # 1) nur Keycloak (+ DB) starten
# Client-Secret kopieren: http://localhost:8080/idp/admin/ (admin / dein
# KEYCLOAK_ADMIN_PASSWORD) -> Realm "hfh-pflege" -> Clients -> pflege-finder
# -> Credentials -> Client secret. In .env als OIDC_CLIENT_SECRET eintragen.

docker compose --profile sso up -d --build    # 2) jetzt App + nginx starten
# Beim ersten Start die Datenbank einmal befuellen:
docker compose cp app/data/pflegestellen.csv app-db:/tmp/pflegestellen.csv
docker compose exec -T app-db psql -v ON_ERROR_STOP=1 -U pl2 -d pflegedb \
  < db/import_centers.sql
# -> https://localhost (Zertifikatswarnung ist bei selbstsigniertem Zertifikat normal)
# -> Login-Redirect zu Keycloak. Es gibt kein Demo-Konto: ein Konto in der
#    Admin-Konsole anlegen und einer Gruppe zuordnen (siehe BETRIEB.md, Server-Inbetriebnahme).
```

**B) Schnell, ohne Login (nur lokale UI-/Datenexploration):**

```bash
cp .env.example .env
sed -i 's/AUTH_ENABLED=true/AUTH_ENABLED=false/' .env
./scripts/generate_dev_cert.sh
docker compose up --build       # kein --profile sso nötig
# Beim ersten Start die Datenbank einmal befuellen:
docker compose cp app/data/pflegestellen.csv app-db:/tmp/pflegestellen.csv
docker compose exec -T app-db psql -v ON_ERROR_STOP=1 -U pl2 -d pflegedb \
  < db/import_centers.sql
# -> https://localhost, ohne Login erreichbar (Warnung dazu steht im Log)
```

**Ohne Docker, nur für schnelle Backend-Entwicklung:**

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r app/requirements.txt -r requirements-dev.txt
# PostgreSQL muss laufen, initialisiertes Schema und APP_DB_PASSWORD in .env.
AUTH_ENABLED=false uvicorn app.main:app --reload
# -> http://localhost:8000
```

## Tests

**Tests und Lint** (laufen in CI vor jedem Build/Deploy, auch für Pull Requests):

```bash
ruff check . && pytest
```

**E2E-Tests mit Playwright** (bedienen die echte Oberfläche in Chromium; laufen
in CI über `.github/workflows/playwright.yml`):

```bash
pip install -r app/requirements.txt -r requirements-e2e.txt
python -m playwright install chromium                     # einmalig
docker compose -f e2e/docker-compose.e2e.yml up -d --wait  # isolierte Test-DB
pytest e2e                                                # startet die App selbst (Port 8800)
pytest e2e --headed --slowmo 300                          # zum Zuschauen
docker compose -f e2e/docker-compose.e2e.yml down -v
```

- **Nie gegen echte Daten:** eigene Compose-Datei/-Projekt (`pl2-hfh-e2e`),
  Datenbank `pflegedb_e2e` auf `127.0.0.1:55432` ohne persistentes Volume, keine
  `.env`. Zeigt `E2E_DATABASE_URL` nicht auf eine lokale `*_e2e`-Datenbank oder ist
  `ENVIRONMENT=production` gesetzt, bricht der Lauf vor dem ersten Test ab.
- **Reproduzierbar:** Vor jedem Test wird die Datenbank geleert und
  `e2e/data/centers.csv` über das echte `db/import_centers.sql` importiert.
- **Login:** Die Test-App läuft aktuell mit `AUTH_ENABLED=false`
  (`e2e/run_app.py`); Tests mit Keycloak-Login (Marker `auth`) folgen in Phase 2.
- **Fehleranalyse:** Bei fehlgeschlagenen Tests liegen Screenshot, Video und Trace
  unter `test-results/<test>/` (`python -m playwright show-trace …/trace.zip`), der
  HTML-Report unter `playwright-report/index.html`, das App-Log unter
  `build/e2e-app.log`. In CI werden sie als Artifact hochgeladen.
- **App-Start:** `pytest e2e` startet die Test-App lokal und in CI auf demselben Weg.
  Optional zum Debuggen: App mit `python e2e/run_app.py` selbst starten und die Tests
  mit `E2E_BASE_URL=http://127.0.0.1:8800 pytest e2e` dagegen laufen lassen.
- `localhost` bewusst vermeiden und `127.0.0.1` verwenden: unter Windows/Docker Desktop
  hängt der IPv6-Versuch (`::1`) sonst ohne Timeout.

API-Dokumentation (Swagger UI) liegt automatisch unter `/api/docs` (ebenfalls
login-pflichtig, sobald `AUTH_ENABLED=true`).

Mehr zu den E2E-Tests: [e2e/README.md](../e2e/README.md).
