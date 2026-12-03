# App: Technik

Technische Details zur Web-Anwendung im Ordner `app/`. Was die App fachlich
tut, steht bildlich in [app/README.md](../app/README.md).

## Aufbau

Die App ist eine FastAPI-Anwendung (Python), die von Gunicorn mit
Uvicorn-Workern ausgeführt wird. Die Oberfläche ist eine server-gerenderte
Jinja2-Seite mit Vanilla JS, ohne Build-Schritt. Warum diese Wahl:
[ARCHITEKTUR.md](ARCHITEKTUR.md#architekturentscheidungen).

| Datei / Ordner | Aufgabe |
|---|---|
| `main.py` | Einstiegspunkt, Startup/Lifespan, Routing, Reihenfolge der Middlewares |
| `config.py` | Einstellungen aus Umgebungsvariablen (`.env`) |
| `database.py`, `models.py`, `schemas.py` | PostgreSQL-Anbindung (SQLAlchemy), ORM-Modelle, Pydantic-Schemas |
| `auth.py` | OIDC-Login gegen Keycloak, Login-Pflicht-Middleware, Rollenprüfung |
| `security.py` | Security-Header-Middleware |
| `gunicorn_worker.py` | Uvicorn-Worker, der den Proxy-Headern von nginx vertraut |
| `keycloak_admin.py` | Zugriff auf die Keycloak-Admin-API für die Benutzerverwaltung |
| `mail_service.py`, `mail_models.py`, `mail_schemas.py` | E-Mail-Übergabe und Versandhistorie |
| `maintenance.py` | ergänzt beim Start die Spalten für manuell gepflegte Einrichtungen in bestehenden Datenbanken |
| `routers/` | API-Endpunkte (siehe unten) |
| `templates/index.html`, `static/` | Oberfläche (CSS, JavaScript) |
| `data/pflegestellen.csv` | versionierter Ausgangs-/Demo-Datensatz |

Die vollständige Projektstruktur steht in
[ENTWICKLUNG.md](ENTWICKLUNG.md#projektstruktur).

## Login und Berechtigungen

Jede Seite und jeder API-Aufruf verlangt einen Login über Keycloak (OpenID
Connect, mit PKCE). Die App merkt sich die angemeldete Person in einem
signierten Session-Cookie und prüft die Rollen `reader`, `editor` und `admin`
serverseitig. Fehlt die Login-Konfiguration, startet die App absichtlich nicht
(fail-fast). Einzelheiten:
[ARCHITEKTUR.md, Sicherheitskonzept](ARCHITEKTUR.md#sicherheitskonzept) und
[Bekannte Einschränkungen](ARCHITEKTUR.md#bekannte-einschränkungen).

## API

Die vollständige, automatisch erzeugte API-Dokumentation liegt unter
`/api/docs` (login-pflichtig).

| Router | Wofür |
|---|---|
| `auth.py` (`/auth/...`) | Login, Callback von Keycloak, Logout, `/auth/me` |
| `routers/centers.py` (`/api/centers`, `/api/bundeslaender`) | Suchen und Filtern, Einrichtungen anlegen, ändern, deaktivieren, manuelle Pflege aufheben |
| `routers/mail.py` (`/api/mail/...`, `/api/mail-history`) | E-Mail vorbereiten, Übergabe dokumentieren, Versandhistorie |
| `routers/admin.py` (`/api/admin/users...`) | Benutzerverwaltung: auflisten, anlegen, sperren, Gruppe wechseln, abmelden, Einmalcode zurücksetzen. Nur für `admin` und nur, wenn eingeschaltet ([BETRIEB.md](BETRIEB.md#benutzerverwaltung-einschalten)) |

## Datenquelle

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
[ImportSkript.md](ImportSkript.md).

Datenbankschema: [DATENBANKSCHEMA.md](DATENBANKSCHEMA.md). Abruf der Daten:
[GetDataFromAPI.md](GetDataFromAPI.md).

## E-Mail-Übergabe

Der Server verschickt keine E-Mails. Er ermittelt die Adressen, teilt sie in
BCC-Gruppen (höchstens 20 Adressen, höchstens 1.800 Zeichen Linklänge) und
baut daraus `mailto:`-Links, die das eigene Mailprogramm öffnet. Jede Übergabe
wird in der Tabelle `mail_history` dokumentiert. Details:
[AP5_EMAIL_HISTORY.md](AP5_EMAIL_HISTORY.md).
