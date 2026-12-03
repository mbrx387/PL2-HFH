# Roadmap

Stand: Oktober 2026 · Anwendung läuft produktiv unter `https://projekthfh.tech`
(Login und automatisches Deployment funktionieren).

Betriebsanleitung (Server-Inbetriebnahme, Keycloak): siehe
[BETRIEB.md, Server-Inbetriebnahme](BETRIEB.md#server-inbetriebnahme).

---

## ✅ Umgesetzt

**Anwendung**
- FastAPI-Webanwendung: Liste von ~4.090 Pflege-/Beratungsstellen mit Suche,
  Filtern (Bundesland, Angebot) und Mehrfachauswahl
- Sammel-E-Mail über das eigene Mailprogramm (`mailto:`), kein Mailversand
  durch den Server
- Persistentes PostgreSQL (`app-db`): Web-App liest `centers`, `services` und
  `center_services`; der ETL-Workflow aktualisiert dieselben Tabellen
- API mit Eingabevalidierung und Begrenzung der Ergebnisgröße

**Login / SSO**
- Login-Pflicht über Keycloak (OpenID Connect), inkl. vollständigem SSO-Logout
- Signiertes Session-Cookie, kein serverseitiger Session-Speicher
- Fail-fast: App startet nicht bei fehlender OIDC-Konfiguration oder
  schwachem/Platzhalter-`SECRET_KEY`

**Keycloak-Betrieb**
- Produktivmodus mit eigener Postgres-Datenbank (persistentes Volume)
- Hostname und Redirect-URIs aus `.env`, automatischer Realm-Import
- Admin-Konsole nur per SSH-Tunnel erreichbar (öffentlich gesperrt)

**Infrastruktur & Sicherheit**
- Docker Compose: App, nginx, Keycloak und getrennte PostgreSQL-Datenbanken
  (`app-db`, `keycloak-db`) im internen Netzwerk
- nginx als TLS-Reverse-Proxy mit Rate-Limiting
- Security-Header (CSP u. a.), Container als Non-Root mit Read-only-Dateisystem
  und Ressourcenlimits

**CI/CD & Qualität**
- GitHub Actions: Lint + Tests → Image-Build (GHCR, Commit-SHA-Tag) →
  Deploy per SSH → Health-Check
- Vorab-Prüfung der Server-`.env` und Zertifikate mit klaren Fehlermeldungen
- Automatisierte Tests (Pytest), Linting (ruff)
- Dependabot + Dependency Graph für alle Abhängigkeiten
- Gitleaks-Pre-Commit-Hook gegen versehentlich eingecheckte Secrets

**Dokumentation**
- README (Architektur, Sicherheitskonzept, Betrieb)
- Einsteiger-Erklärung `docs/erklaerung.html`

---

## 🔜 Als Nächstes

### Vor dem offiziellen Go-Live
- [x] TLS-Zertifikat automatisieren (Let's Encrypt / certbot): seit 15.11.2026 webroot ohne nginx-Pause, Deploy-Hook kopiert und lädt nginx neu, täglicher Ablauf-Check (`docs/NGINX.md`, Abschnitt certbot)
- [ ] Echte persönliche Nutzer- und Admin-Konten anlegen und einer Gruppe
  (`Lesend`, `Redaktion`, `Admins`) zuordnen; Konsolenrechte separat freigeben.
  Der Demo-User ist aus dem Realm-Import entfernt; auf dem Server einmalig
  `./keycloak/configure.sh --delete-demo` ausführen.
- [ ] Logout-Redirect-URI im Realm-Import korrigieren (aktuell manuell gesetzt)
- [ ] Impressum und Datenschutzerklärung (ohne Login erreichbar)
- [ ] Keycloak-Härtung auf dem Server anwenden: `./keycloak/configure.sh`
      (Brute-Force-Schutz, Passwort-Richtlinie, Audit, OTP, Gruppen; im Repo
      vorbereitet). „Passwort vergessen“ erst mit E-Mail-Versand wieder einschalten
- [x] Regelmäßige Backups beider Datenbanken (`scripts/backup_db.sh`,
      Custom-Format `pg_dump -Fc`, 14 Tage Rotation, Cron-Beispiel und
      dokumentierte/praxiserprobte Restore-Prozedur)

### Backend
- [ ] Login-Prüfung von Middleware auf FastAPI-Dependency umstellen
- [x] Rollen/Rechte: `reader` liest; `editor` und `admin` dürfen Verzeichnisdaten ändern.
  Keycloak-Client-Rollen werden serverseitig geprüft; Konsolenrechte bleiben separat.
- [ ] Session an Token-Ablauf in Keycloak koppeln
- [ ] Debug-Endpunkt `/auth/me` nur in der Entwicklung bereitstellen
- [ ] CSV beim Import validieren (fehlerhafte Zeilen melden statt still übernehmen)
- [ ] Tests erweitern (Login-Callback, Logout, Datenimport)

### Betrieb / CI
- [x] Zwei Stufen: INT (jeder PR) und PROD (Merge nach `main`, erst nach grünem INT),
  ein gemeinsames Deploy-Skript, Hostname per `PUBLIC_HOST` ([`BETRIEB.md`](BETRIEB.md))
- [ ] HFH-Server als PROD einrichten und Daten umziehen ([`BETRIEB.md`](BETRIEB.md), Phasen 1–3)
- [ ] `backup.sh` ins Repo holen (liegt bisher nur auf dem Server), Cron + Kopie außerhalb
- [ ] Automatischer Rollback bei fehlgeschlagenem Health-Check
- [ ] GitHub Actions aktualisieren (Node-20-Deprecation) und auf Commit-SHAs pinnen
- [x] Uptime Kuma und Netdata als optionales Docker-Compose-Profil `monitoring`,
      nur intern und per nginx-TLS-Proxy mit Basic Auth erreichbar
- [ ] Externen Alarmkanal (E-Mail/Telegram) in Uptime Kuma konfigurieren

### Später / optional
- [ ] Automatischer Daten-Sync aus einer offiziellen Quelle statt CSV-Pflege
- [ ] Warnung/Aufteilung bei sehr vielen E-Mail-Empfängern (`mailto:`-Längenlimit)
- [ ] Kartenansicht (Geokoordinaten sind vorhanden)
- [x] UI-Tests (Playwright): Smoke-/Critical-Path-Tests ohne Login (`e2e/`, Workflow `playwright.yml`)
- [ ] UI-Tests mit Keycloak-Login (Phase 2: Test-Realm-Setup, Rollen, Logout)
- [ ] Anbindung an einen zentralen Hochschul-Login (Keycloak als Identity Broker)
