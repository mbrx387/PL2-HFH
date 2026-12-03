# Architektur

Technische Hintergründe zum Pflegezentren-Finder: welche Entscheidungen wir
getroffen haben und warum, wie der Server aufgebaut ist, wie die Anwendung
geschützt ist und wo ihre Grenzen liegen. Die bildliche Übersicht steht im
[README](../README.md).

## Architekturentscheidungen

| Frage | Entscheidung | Warum |
|---|---|---|
| Framework | **FastAPI (Python)** | Klein, schnell erlernbar, automatische OpenAPI-Doku unter `/api/docs`, native Typvalidierung (Pydantic), asynchron-fähig, sehr verbreitet – gute Basis für ein Hochschulprojekt mit wechselnden Mitwirkenden. |
| Datenhaltung | **PostgreSQL über SQLAlchemy**, Kerntabellen `centers`, `services` und `center_services`; Schema aus `db/init/`, Befüllung per ETL-CSV-Import | Persistente Daten und eine gemeinsame Datenquelle für App und Importjob. Zusätzlich speichert `mail_history` die Übergaben an das Mailprogramm. PostgreSQL bleibt nur im internen Compose-Netzwerk erreichbar. |
| Frontend | **Server-gerenderte Jinja2-Seite + Vanilla JS**, kein SPA-Framework | Kein Build-Schritt, kein Node-Toolchain-Overhead im Container, niedrige Einstiegshürde fürs Team; ausreichend für Verzeichnis, Dashboard, Datenpflege und E-Mail-Funktionen. |
| Mailversand | **`mailto:`-Link im Browser** statt serverseitigem SMTP-Versand | Erfüllt die Vorgabe „über die eigene Standardmailbox versenden“ exakt, UND: der Server verarbeitet dadurch keine SMTP-Zugangsdaten und hat keinen Angriffsvektor „Mailrelay-Missbrauch“. Sicherheits- und Datenschutzvorteil in einem. Seit AP5 ermittelt der Server die Adressen, teilt sie in BCC-Gruppen (max. 20) und dokumentiert jede Übergabe an das Mailprogramm in `mail_history` ([Details](AP5_EMAIL_HISTORY.md)). |
| Containerisierung | **Docker Compose** (nicht Swarm/Kubernetes) | Ein Ubuntu-Server, überschaubare Last, kleines Team. Docker Compose deckt App, Reverse Proxy, Keycloak (Profil `sso`) und optionales Monitoring ab, ohne die Betriebskomplexität eines Cluster-Orchestrators. Migration zu Swarm/K8s bleibt möglich, ist aber aktuell nicht gerechtfertigt (siehe [Hosting-Konzept](#hosting-konzept)). |
| Netzwerk-Exposition | **Nginx als TLS-Reverse-Proxy**, App-Container nur intern erreichbar | HTTPS-Terminierung, Security-Header, Rate-Limiting an einer zentralen Stelle statt in der Anwendung; die FastAPI-App selbst ist vom Host/Internet aus nicht direkt erreichbar. |
| Login/SSO | **Aktiv**: OpenID Connect gegen **Keycloak** (`docker-compose`-Profil `sso`), erzwungen über eine App-Middleware | Kein selbstgebautes Login (Passwort-Handling, Brute-Force-Schutz etc. sind fehleranfällig) – ein etablierter Open-Source-IdP übernimmt das. Details/Betrieb siehe [Sicherheitskonzept](#sicherheitskonzept) und [BETRIEB.md](BETRIEB.md#server-inbetriebnahme). |

Die ausführliche technische Bewertung der Datenhaltung (verglichene Optionen,
Bewertungsmatrix, Schema-Entscheidung, Import-Weg) steht in
[docs/TECHNISCHE_BEWERTUNG_DATENBANK.md](TECHNISCHE_BEWERTUNG_DATENBANK.md) (Issue #29).

## Hosting-Konzept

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

Die beiden Server INT und PROD sind in [BETRIEB.md](BETRIEB.md) beschrieben.

## Sicherheitskonzept

Da personenbezogene/institutionelle Kontaktdaten (E-Mail-Adressen von
Beratungsstellen) verarbeitet werden und die Anwendung öffentlich erreichbar
ist, ist Sicherheit Teil der Architektur:

- **HTTPS/TLS**: Terminierung in nginx. Auf dem Server stellt **certbot**
  das Let's-Encrypt-Zertifikat aus und verlängert es (Webroot-Methode über
  `/.well-known/acme-challenge/`, Deploy-Hook `scripts/certbot-deploy-hook.sh`
  kopiert es nach `nginx/certs/` und lädt nginx neu); lokal gibt es ein
  selbstsigniertes Dev-Zertifikat über `scripts/generate_dev_cert.sh`.
  HTTP wird per 301 auf HTTPS umgeleitet, `Strict-Transport-Security` ist
  gesetzt. Einrichtung und Fallstricke: [NGINX.md](NGINX.md#certbot).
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
  [AP5_EMAIL_HISTORY.md](AP5_EMAIL_HISTORY.md)).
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
  allen drei Rollen mit `read_centers` offen. Der App-`admin` kann zusätzlich
  Benutzer in der App verwalten, sofern die Benutzerverwaltung eingeschaltet ist
  ([BETRIEB.md](BETRIEB.md#benutzerverwaltung-einschalten)); sonst werden
  Benutzerkonten und Gruppenzuordnungen in der Keycloak-Konsole verwaltet.
- **Fail-fast statt fail-open**: Ist `AUTH_ENABLED=true` (Default) gesetzt,
  aber OIDC nicht vollständig konfiguriert, **startet die App absichtlich
  gar nicht** – lieber ein sofort sichtbarer Fehler beim Start als eine
  unbemerkt offene Anwendung. Für schnelle lokale UI-Exploration ohne
  Keycloak kann `AUTH_ENABLED=false` gesetzt werden (mit lauter Warnung im
  Log) – nicht für den Produktivbetrieb. Genauso wird ein unveränderter
  `SECRET_KEY` (signiert das Session-Cookie) im Produktivmodus abgelehnt.
- Betriebsanleitung für Keycloak (Realm-Import, Client-Secret, Bootstrapping-
  Reihenfolge) steht in [BETRIEB.md](BETRIEB.md#server-inbetriebnahme) und [KEYCLOAK.md](KEYCLOAK.md).

## Bekannte Einschränkungen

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
- Die Berechtigungen sind rollenbasiert (siehe [Sicherheitskonzept](#sicherheitskonzept)), die
  Benutzerverwaltung in der App ist ab Werk ausgeschaltet. Solange sie aus ist,
  erfolgt sie über die Keycloak-Konsole.
- Nutzerbezogene Zustände (z.B. „gemerkte Auswahl über Sessions hinweg“) gibt
  es noch nicht. Die Verzeichnisdaten selbst liegen persistent in PostgreSQL.
