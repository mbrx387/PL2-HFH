# PL2-HFH – Pflegezentren-Finder

Entwicklung einer Datenbank zur Bedarfsermittlung pflegender Angehöriger.

Die Anwendung bietet ein durchsuchbares und filterbares Verzeichnis von
Pflege- und Beratungsstellen, rollenbasierte Datenpflege, eine Übersicht sowie
die Vorbereitung und Dokumentation von BCC-E-Mail-Übergaben. E-Mails werden
über das **eigene, lokal konfigurierte Mailprogramm** ausgelöst (Outlook,
Apple Mail, Thunderbird oder ein anderes konfiguriertes Mailprogramm) – der
Server verschickt selbst keine E-Mails. Quelldaten werden separat per
ETL-CSV-Import in die Datenbank übernommen.

Dieses Dokument beschreibt Funktionen, Architektur und Betrieb der Anwendung.
Den aktuellen Umsetzungsstand und geplante Arbeiten hält die
[Roadmap](docs/ROADMAP.md) fest.

---

## 1. Architekturentscheidungen im Überblick

| Frage | Entscheidung | Warum |
|---|---|---|
| Framework | **FastAPI (Python)** | Klein, schnell erlernbar, automatische OpenAPI-Doku unter `/api/docs`, native Typvalidierung (Pydantic), asynchron-fähig, sehr verbreitet – gute Basis für ein Hochschulprojekt mit wechselnden Mitwirkenden. |
| Datenhaltung | **PostgreSQL über SQLAlchemy**, Kerntabellen `centers`, `services` und `center_services`; Schema aus `db/init/`, Befüllung per ETL-CSV-Import | Persistente Daten und eine gemeinsame Datenquelle für App und Importjob. Zusätzlich speichert `mail_history` die Übergaben an das Mailprogramm. PostgreSQL bleibt nur im internen Compose-Netzwerk erreichbar. |
| Frontend | **Server-gerenderte Jinja2-Seite + Vanilla JS**, kein SPA-Framework | Kein Build-Schritt, kein Node-Toolchain-Overhead im Container, niedrige Einstiegshürde fürs Team; ausreichend für Verzeichnis, Dashboard, Datenpflege und E-Mail-Funktionen. |
| Mailversand | **`mailto:`-Link im Browser** statt serverseitigem SMTP-Versand | Erfüllt die Vorgabe „über die eigene Standardmailbox versenden“ exakt, UND: der Server verarbeitet dadurch keine SMTP-Zugangsdaten und hat keinen Angriffsvektor „Mailrelay-Missbrauch“. Sicherheits- und Datenschutzvorteil in einem. Seit AP5 ermittelt der Server die Adressen, teilt sie in BCC-Gruppen (max. 20) und dokumentiert jede Übergabe an das Mailprogramm in `mail_history` ([Details](docs/AP5_EMAIL_HISTORY.md)). |
| Containerisierung | **Docker Compose** (nicht Swarm/Kubernetes) | Ein Ubuntu-Server, überschaubare Last, kleines Team. Docker Compose deckt App, Reverse Proxy, Keycloak (Profil `sso`) und optionales Monitoring ab, ohne die Betriebskomplexität eines Cluster-Orchestrators. Migration zu Swarm/K8s bleibt möglich, ist aber aktuell nicht gerechtfertigt (siehe Abschnitt 4). |
| Netzwerk-Exposition | **Nginx als TLS-Reverse-Proxy**, App-Container nur intern erreichbar | HTTPS-Terminierung, Security-Header, Rate-Limiting an einer zentralen Stelle statt in der Anwendung; die FastAPI-App selbst ist vom Host/Internet aus nicht direkt erreichbar. |
| Login/SSO | **Aktiv**: OpenID Connect gegen **Keycloak** (`docker-compose`-Profil `sso`), erzwungen über eine App-Middleware | Kein selbstgebautes Login (Passwort-Handling, Brute-Force-Schutz etc. sind fehleranfällig) – ein etablierter Open-Source-IdP übernimmt das. Details/Betrieb siehe [Abschnitt 5](#5-sicherheitskonzept) und [Abschnitt 8](#8-server-inbetriebnahme). |

Die ausführliche technische Bewertung der Datenhaltung (verglichene Optionen,
Bewertungsmatrix, Schema-Entscheidung, Import-Weg) steht in
[docs/TECHNISCHE_BEWERTUNG_DATENBANK.md](docs/TECHNISCHE_BEWERTUNG_DATENBANK.md) (Issue #29).

---

## 2. Projektstruktur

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
│   └── README.md                 # nginx + certbot einfach erklaert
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
├── docs/BETRIEB.md               # INT/PROD: Ablauf, Einrichtung HFH-Server, Runbook
└── docs/ROADMAP.md               # Umgesetzter Stand / nächste Schritte
```

## 3. Datenquelle

`app/data/pflegestellen.csv` ist ein versionierter Ausgangs-/Demo-Datensatz.
Der wöchentliche ETL-Workflow (`GetDataFromAPI`) legt die neue CSV per SCP auf
dem Server ab; ein Server-Cron (`scripts/import_latest_centers.sh`) importiert
sie transaktional mit `db/import_centers.sql` in die persistente
PostgreSQL-Datenbank `app-db`. Manuell gepflegte Einrichtungen
(`manuell_gepflegt`, Issue #85) werden dabei weder überschrieben noch
dupliziert; IDs ab 1.000.000 sind manuellen Einträgen vorbehalten und brechen
den Import ab, falls sie in der CSV auftauchen. Die Web-App liest direkt aus
denselben Tabellen; sie lädt oder überschreibt die Daten nicht beim Start.
`unsere_id` wird als stabile `centers.id` übernommen. Das PostgreSQL-Volume
`app-db-data` bleibt über Container-Neustarts erhalten.
Details zu Import-Cronjob und Datenbank-Backups stehen in
[ImportSkript.md](docs/ImportSkript.md).

## 4. Hosting-Konzept

**Zielumgebung:** ein einzelner Ubuntu-Server (vom Auftraggeber/der
Hochschule bereitgestellt), kein verteiltes Cluster.

```
Internet
   │  Port 443/80
   ▼
┌─────────────────────────────────────────┐
│ Ubuntu Server                            │
│                                          │
│  ┌────────────┐      ┌────────────────┐ │
│  │   nginx    │◄────►│   FastAPI-App   │ │
│  │ (TLS-Proxy)│      │ (Gunicorn+      │ │
│  │ Port 80/443│      │  Uvicorn-Worker)│ │
│  └────────────┘      └──────┬─────────┘ │
│                              │           │
│                       ┌──────▼─────────┐ │
│                       │    app-db       │ │
│                       │  PostgreSQL     │ │
│                       └────────────────┘ │
│        │ Compose-Profil "sso"            │
│  ┌────────────┐                          │
│  │  Keycloak  │  (Login, /idp/…)        │
│  └────────────┘                          │
│                                          │
│   docker network "internal" (bridge)     │
└─────────────────────────────────────────┘
```

**Warum Docker Compose statt Docker Swarm/Kubernetes?**
Wir haben einen einzelnen Server, ein kleines Team und einen überschaubaren
Funktionsumfang (eine Web-App + Reverse Proxy und Keycloak im Profil `sso`). Ein
Cluster-Orchestrator bringt hier nur zusätzliche Betriebskomplexität
(Multi-Node-Netzwerke, Secrets-Management, Rolling-Update-Mechanik) ohne
echten Nutzen – es gibt nichts zu skalieren oder auszufallsichern. Docker
Compose deckt die Anforderungen (mehrere Container, definierte Startreihenfolge,
internes Netzwerk, Healthchecks, Ressourcenlimits, `.env`-basierte
Konfiguration) vollständig ab und ist für ein Hochschulteam ohne dedizierten
Infra-Betrieb deutlich wartbarer. Sollte die Anwendung später mehrere Server
oder Hochverfügbarkeit brauchen, ist der Umstieg auf Swarm/Kubernetes
möglich, aber aktuell nicht durch einen echten Bedarf gedeckt (YAGNI).

**Warum ist die FastAPI-App nicht direkt am Host-Port exponiert?**
Nur `nginx` published Ports 80/443 an den Host; die App ist ausschließlich
im internen Docker-Netzwerk erreichbar (`expose`, nicht `ports`). Damit läuft
jeglicher öffentliche Traffic zwingend durch die TLS-Terminierung und die
Security-/Rate-Limiting-Regeln von nginx, bevor er die Anwendung erreicht.

**Warum Gunicorn+Uvicorn-Worker statt `uvicorn --reload`?**
`--reload` ist ein Entwicklungs-Feature. Im Produktivbetrieb sorgt Gunicorn
für Prozess-Management (mehrere Worker-Prozesse, Neustart bei Absturz,
Timeouts) – Standardmuster für FastAPI-Deployments.

## 5. Sicherheitskonzept

Da personenbezogene/institutionelle Kontaktdaten (E-Mail-Adressen von
Beratungsstellen) verarbeitet werden und die Anwendung öffentlich erreichbar
ist, ist Sicherheit Teil der Architektur:

- **HTTPS/TLS**: Terminierung in nginx. Auf dem Server stellt **certbot**
  das Let's-Encrypt-Zertifikat aus und verlängert es (Webroot-Methode über
  `/.well-known/acme-challenge/`, Deploy-Hook `scripts/certbot-deploy-hook.sh`
  kopiert es nach `nginx/certs/` und lädt nginx neu); lokal gibt es ein
  selbstsigniertes Dev-Zertifikat über `scripts/generate_dev_cert.sh`.
  HTTP wird per 301 auf HTTPS umgeleitet, `Strict-Transport-Security` ist
  gesetzt. Einrichtung und Fallstricke: [`nginx/README.md`](nginx/README.md).
- **Security-Header**: `X-Content-Type-Options`, `X-Frame-Options`,
  `Content-Security-Policy`, `Referrer-Policy`, `Permissions-Policy` werden
  in der Anwendung selbst gesetzt (`app/security.py`) – unabhängig vom
  Auth-Konzept sinnvoll.
- **Kein serverseitiger Mailversand**: Der `mailto:`-Ansatz bedeutet, es
   gibt keine SMTP-Zugangsdaten im System und keinen Vektor für
  Mailrelay-Missbrauch/Spam über die Anwendung. Seit AP5 speichert die
  Tabelle `mail_history` Betreff, Text, BCC-Adressen und die angemeldete
  Person jeder Übergabe an das Mailprogramm. Lesen dürfen alle angemeldeten
  Rollen mit `read_centers` (`reader`, `editor`, `admin`). Eine automatische
  Aufbewahrungs- oder Löschfrist ist nicht implementiert (siehe
  [AP5_EMAIL_HISTORY.md](docs/AP5_EMAIL_HISTORY.md)).
- **Least Privilege im Container**: Der App-Container läuft als
  Non-Root-User, das Dateisystem ist `read_only` (nur `/tmp` beschreibar via
  `tmpfs`), Ressourcenlimits (CPU/RAM) sind gesetzt.
- **Keine Secrets im Repository**: Konfiguration ausschließlich über `.env`
  (siehe `.env.example`), `.env` ist in `.gitignore`.
- **Rate-Limiting** auf nginx-Ebene gegen automatisiertes Abgreifen der
  Kontaktliste oder Missbrauch der Such-API.
- **Server-seitige Begrenzung der Listengröße** (`limit`/`max 500` pro
  API-Aufruf) – niemand kann den kompletten Datensatz in einem Request
  abziehen.
- **Login/SSO über Keycloak (OpenID Connect), erzwungen für die gesamte
  App**: `app/auth.py` registriert einen OIDC-Client (via `authlib`) und
  hängt eine `LoginRequiredMiddleware` vor `/` und `/api/*` – ohne gültige,
  signierte Session (Login bei Keycloak) kommt niemand rein. Ausgenommen
  sind nur der Login-Flow selbst (`/auth/*`), statische Assets und
  `/healthz`. Kein selbstgebautes Passwort-Handling: Authentifizierung,
  Brute-Force-Schutz, Passwort-Reset laufen komplett über Keycloak.
- **Rollen und Berechtigungen**: Die App prüft Berechtigungen serverseitig.
  `reader` darf lesen; `editor` und `admin` dürfen zusätzlich Einrichtungen
  anlegen, ändern und deaktivieren. E-Mail-Funktionen und -Historie stehen
  allen drei Rollen mit `read_centers` offen. Der App-`admin` erhält keine
  zusätzliche Benutzerverwaltung; Benutzerkonten und Gruppenzuordnungen werden
  in Keycloak verwaltet.
- **Fail-fast statt fail-open**: Ist `AUTH_ENABLED=true` (Default) gesetzt,
  aber OIDC nicht vollständig konfiguriert, **startet die App absichtlich
  gar nicht** – lieber ein sofort sichtbarer Fehler beim Start als eine
  unbemerkt offene Anwendung. Für schnelle lokale UI-Exploration ohne
  Keycloak kann `AUTH_ENABLED=false` gesetzt werden (mit lauter Warnung im
  Log) – nicht für den Produktivbetrieb. Genauso wird ein unveränderter
  `SECRET_KEY` (signiert das Session-Cookie) im Produktivmodus abgelehnt.
- Betriebsanleitung für Keycloak (Realm-Import, Client-Secret, Bootstrapping-
  Reihenfolge) steht in [Abschnitt 8](#8-server-inbetriebnahme).

## 6. Bekannte Einschränkungen (aktueller Stand)

- `mailto:`-Links haben in der Praxis ein Längenlimit (abhängig vom
    Mailprogramm, z.B. Outlook ~1.800–2.000 Zeichen). Seit AP5 teilt der
  Server große Auswahlen in BCC-Gruppen mit höchstens 20 Adressen und
  höchstens 1.800 Zeichen Linklänge (`MAIL_MAX_MAILTO_LENGTH`); jede Gruppe
  wird per eigenem Klick geöffnet. Ob die Mail im Mailprogramm tatsächlich
  abgeschickt wurde, kann die Anwendung nicht feststellen – die Historie
  dokumentiert die Übergabe. Den tatsächlichen Versand bestätigt die Person
  danach in der Versandhistorie von Hand („Versendet“/„Nicht versendet“).
- Der Login-Zustand liegt nur im signierten Session-Cookie; einen
  serverseitigen Session-Store gibt es nicht. Das Cookie hat eine Laufzeit
  von 30 Minuten und wird bei Nutzung erneuert. Die App prüft die aktuelle
  Keycloak-Sitzung oder den Kontostatus nicht bei jeder Anfrage erneut.
  Deshalb widerruft das Beenden einer Keycloak-Sitzung oder Deaktivieren eines
  Kontos ein bereits ausgestelltes App-Cookie nicht notwendigerweise sofort;
  die lokale App-Abmeldung löscht das Cookie.
- Die Berechtigungen sind rollenbasiert (siehe Abschnitt 5), aber die
  Benutzerverwaltung ist nicht in der App aktiviert und erfolgt über die
  Keycloak-Konsole.
- Nutzerbezogene Zustände (z.B. „gemerkte Auswahl über Sessions hinweg“) gibt
  es noch nicht. Die Verzeichnisdaten selbst liegen persistent in PostgreSQL.

## 7. Lokal starten

Da Login jetzt erzwungen wird (Abschnitt 5), braucht der vollständige Start
Keycloak *vor* der App. Server-Variante: [Abschnitt 8](#8-server-inbetriebnahme).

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
#    Admin-Konsole anlegen und einer Gruppe zuordnen (siehe Abschnitt 8).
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

## 8. Server-Inbetriebnahme

Es gibt zwei Server: **INT** (`projekthfh.tech`, bekommt jeden PR) und
**PROD** (HFH-Server `v2202610444932546348.hotsrv.de`, bekommt nur Merges nach `main`, erst nachdem INT mit
demselben Commit grün ist). Ablauf, Namen der Secrets und die Einrichtung des
HFH-Servers: [`docs/BETRIEB.md`](docs/BETRIEB.md). Die Schritte unten gelten
für **beide** Server, jeweils mit eigener `.env`.

Deploys laufen automatisch per GitHub Actions (`.github/workflows/deploy.yml`).
Einmalig auf dem Server nötig, weil das Keycloak-Client-Secret erst nach dem
Realm-Import existiert:

1. **`.env` anlegen** unter `/opt/pl2-hfh/.env` (Vorlage: `.env.example`),
   alle Werte außer `OIDC_CLIENT_SECRET` setzen. TLS-Zertifikat per certbot
   ausstellen und nach `nginx/certs/fullchain.pem` und `privkey.pem` legen
   (Schritt für Schritt: [`nginx/README.md`](nginx/README.md), Abschnitt certbot).
2. **Keycloak starten:** `docker compose --profile sso up -d keycloak-db keycloak`
3. **Admin-Konsole per SSH-Tunnel** öffnen (öffentlich gesperrt):
   `ssh -L 8080:localhost:8080 <user>@<server>`, dann
   `http://localhost:8080/idp/admin/` (Benutzer `admin`).
4. **Einmalig: Login der Konsole auf den Tunnel umbiegen** – sonst leitet
   Keycloak den Admin-Login auf die öffentliche Domain um:
   ```bash
   docker compose exec -it keycloak /opt/keycloak/bin/kcadm.sh config credentials \
     --server http://localhost:8080/idp --realm master --user admin
   docker compose exec keycloak /opt/keycloak/bin/kcadm.sh update realms/master \
     -s 'attributes.frontendUrl=http://localhost:8080/idp'
   ```
5. **Client prüfen und Secret holen:** Realm `hfh-pflege` → Clients →
   `pflege-finder`
   - Settings: *Valid redirect URIs* `<APP_PUBLIC_URL>/auth/callback`,
     *Valid post logout redirect URIs* `<APP_PUBLIC_URL>/`
   - Credentials: *Client secret* kopieren und in `.env` als
     `OIDC_CLIENT_SECRET` eintragen.
6. **Benutzer und Rollen einrichten:** Im Realm `hfh-pflege` unter *Users* für jede
   Person ein eigenes Konto anlegen. Unter *Credentials* ein temporäres Passwort
   setzen und sicher über einen freigegebenen Kanal übermitteln. Danach unter
   *Groups* → *Join group* genau einer Gruppe zuordnen: `Lesend` (Rolle
   `reader`), `Redaktion` (`editor`) oder `Admins` (`admin`). Die Gruppen tragen
   die Client-Rollen des Clients `pflege-finder`. Keine gemeinsamen Konten
   verwenden; ein Demo-Konto gibt es nicht mehr. Neue Konten müssen beim ersten
   Login einen Einmalcode (OTP-App) einrichten.
   - `reader`: Verzeichnis lesen.
   - `editor`: lesen, anlegen, ändern und Stellen deaktivieren.
   - `admin`: dieselben Verzeichnisrechte wie `editor`; eine Nutzerverwaltung in
     der App gibt es nicht.
   - Die Client-Rolle `admin` verleiht **keine** Rechte in der Keycloak-Konsole.
     Personen, die Konten verwalten sollen, benötigen dafür eine separat und
     gezielt freigegebene Keycloak-Berechtigung im Realm `hfh-pflege`. Den
     globalen `master`-Admin nicht für den täglichen Betrieb verwenden.
   - Rollenänderungen werden nach Abmelden und erneutem Anmelden wirksam.
     Keycloaks Sitzung ist auf 30 Minuten Leerlauf bzw. höchstens acht Stunden
     begrenzt; das App-Cookie hat eine Laufzeit von 30 Minuten und wird bei
     Nutzung erneuert. Die App gleicht Rollen und Keycloak-Sitzungsstatus nicht
     laufend ab (siehe [Einschränkungen](#6-bekannte-einschränkungen-aktueller-stand)).
   - Konten deaktivieren: Benutzerkonto in Keycloak öffnen und *Enabled*
     ausschalten. Passwort zurücksetzen: *Credentials* → Passwort zurücksetzen;
     E-Mail-Reset funktioniert nur mit eingerichteter Keycloak-Mail-Konfiguration.
7. **Deploy erneut auslösen** (Actions → „Re-run failed jobs“) oder
   `docker compose --profile sso up -d`.

### Keycloak-Einstellungen: Realm-Datei, Skript, manuell

`keycloak/realm-export.json` enthält alle Sicherheits- und Rollen-Einstellungen,
wird aber **nur beim allerersten Start** (leere Keycloak-Datenbank) importiert.
Für einen bestehenden Realm setzt `keycloak/configure.sh` dieselben Werte per
`kcadm.sh`; das Skript kann beliebig oft laufen.

| Situation | Was zu tun ist |
|---|---|
| Normales Deployment (Push auf `main`) | Nichts. Die Einstellungen liegen in `keycloak-db`. |
| Einstellungen in der Realm-Datei geändert | `./keycloak/configure.sh` auf dem Server ausführen (und das Skript mitpflegen). |
| Neuer Server / leeres Volume | Schritte 1–7 oben, danach einmal `./keycloak/configure.sh`. |

```bash
cd /opt/pl2-hfh
./keycloak/configure.sh                 # fragt das Admin-Passwort ab
./keycloak/configure.sh --delete-demo   # entfernt zusätzlich ein altes Demo-Konto
./keycloak/configure.sh --enforce-pkce  # erst NACH dem Deploy der App-Version mit PKCE
```

Was die Realm-Datei und das Skript setzen:

| Einstellung | Wert | Realm-Datei | Skript |
|---|---|---|---|
| Schutz gegen Passwort-Raten | Sperre nach 5 Fehlversuchen, +60 s je Versuch, max. 15 min | ja | ja |
| Passwort-Richtlinie | mind. 12 Zeichen, nicht Benutzername/E-Mail, Historie 3 | ja | ja |
| „Passwort vergessen“ | aus, bis E-Mail-Versand eingerichtet ist | ja | ja |
| „Angemeldet bleiben“ | aus | ja | ja |
| Sprache | Deutsch (Standard), Englisch | ja | ja |
| Sitzungen | 30 min Leerlauf, max. 8 h, Access-Token 5 min | ja | ja |
| Audit-Protokoll | Benutzer- und Admin-Events, 30 Tage | ja | ja |
| Client-Rollen `reader`/`editor`/`admin`, Claim `roles` | wie in `app/auth.py` erwartet | ja | ja |
| Gruppen `Lesend`/`Redaktion`/`Admins` | tragen je eine Rolle | ja | ja |
| „Full scope allowed“ | aus (nur eigene Rollen im Token) | ja | ja |
| PKCE (S256) | erzwungen | ja | nur mit `--enforce-pkce` |
| Einmalcode (OTP) für neue Konten | Pflicht beim ersten Login | nein | ja |
| Login-Schutz im Realm `master` | wie oben | nein | ja |

### Leichtgewichtiges Monitoring

Das Profil `monitoring` startet Uptime Kuma und Netdata:

```bash
cd /opt/pl2-hfh
./scripts/setup_monitoring.sh
docker compose --profile sso --profile monitoring up -d
```

Die Dashboards werden nur über HTTPS und Basic Auth angeboten:

- Uptime Kuma: `https://kuma.pflege-finder.example.org/` – **eigene Subdomain**, weil Kuma keinen Subpath-Betrieb unterstützt (Redirects/Assets zeigen auf `/`, nicht auf `/kuma/`). Voraussetzungen: DNS-Record `kuma.<domain>` auf die Server-IP und certbot-Zertifikat um die Subdomain erweitern (siehe `nginx/README.md`, Abschnitt 7). Alte Aufrufe von `https://pflege-finder.example.org/kuma/...` leitet nginx auf die Subdomain um.
- Netdata: `https://netdata.pflege-finder.example.org/` (eigene Subdomain wie Kuma; Voraussetzungen: DNS-Record `netdata.<domain>` auf die Server-IP und certbot-SAN erweitern, siehe `nginx/README.md`)

Uptime Kuma prüft den bestehenden HTTPS-Endpunkt
`https://pflege-finder.example.org/healthz` sowie optional die Keycloak-Seite
`https://pflege-finder.example.org/idp/realms/hfh-pflege/.well-known/openid-configuration`.
Ein Ausfall erzeugt einen Alarm nur, wenn in der Kuma-Oberfläche ein
Benachrichtigungskanal aktiviert wird.

Für spätere E-Mail-Alarme dient Uptime Kuma als Konfigurationsstelle: Unter
_Settings → Notifications_ einen SMTP-Typ hinzufügen, SMTP-Host/Port und
Anmeldedaten eintragen und den Kanal allen Produktivmonitors zuweisen. Diese
SMTP-Zugangsdaten gehören in Uptime Kuma beziehungsweise in die Passwort-/Secrets
-Verwaltung des Betreibers, nicht in Git oder `.env`. Nach Einrichtung sollten
Ausfall- und Wiederherstellungs-Mails getestet werden.

Netdata läuft lokal ohne Netdata-Cloud-Verbindung. Es liefert CPU, RAM, Disk,
Netzwerk und Docker-Container-Metriken. PostgreSQL-Metriken werden durch die
automatische Agent-Erkennung ergänzt; zuerst `docker compose logs netdata`
prüfen, falls ein Modul nicht erscheint.

**Alarminterpretation und Maßnahmen:**

- `/healthz` nicht erreichbar: zuerst `docker compose ps` und
  `docker compose logs --tail=100 app nginx app-db` prüfen.
- Keycloak nicht erreichbar: `docker compose ps keycloak keycloak-db` und
  `docker compose logs --tail=100 keycloak keycloak-db` prüfen.
- CPU/RAM/Disk alarmiert: `docker stats`, `df -h` und die Netdata-Dashboards prüfen.
- Für einen HTTP-502- oder Timeout-Alarm nginx, App und Abhängigkeiten gemeinsam prüfen.
- Bei Zertifikatsalarm auf Ablaufzeit und den Certbot-Timer prüfen.

### Datenbank-Backups

Regelmäßige Dumps für `pflegedb` und `keycloak` erstellt
`scripts/backup_db.sh` als PostgreSQL-Custom-Format mit `pg_dump -Fc`. Das
Skript rotiert Dateien nach 14 Tagen und prüft jeden Dump mit `pg_restore --list`.
Cron-Einrichtung, Restore- und Testvorgänge stehen in
[`keycloak/README.md`](keycloak/README.md), Abschnitt 11.

Immer manuell (stehen bewusst nicht im Repository): Secrets in der `.env`,
Client-Secret aus der Konsole übernehmen (Schritt 5), `frontendUrl` des
`master`-Realms (Schritt 4), persönliche Admin-Konten, echte Benutzer und ihre
Gruppen, TLS-Zertifikat, Backups.

Fehlt etwas in der `.env`, bricht der Deploy-Job mit einer Meldung ab, die die
fehlenden Variablen benennt.

---

Umgesetzter Stand und nächste Schritte: siehe [`docs/ROADMAP.md`](docs/ROADMAP.md).
