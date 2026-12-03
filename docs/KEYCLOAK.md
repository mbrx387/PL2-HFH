# Keycloak: Technik

Wie Keycloak bei uns betrieben wird: Einrichtung, Einstellungen, Aufgaben in
der Admin-Konsole, Updates und Fehlersuche. Was Keycloak fachlich tut, steht
bildlich in [keycloak/README.md](../keycloak/README.md). Backups und
Wiederherstellung der Keycloak-Datenbank:
[BETRIEB.md](BETRIEB.md#datenbank-backups-und-wiederherstellung).

## Wie Keycloak bei uns läuft

```mermaid
flowchart LR
    B([🌐 Browser]) -->|HTTPS| N[🚪 nginx<br/>Türsteher]
    N -->|/idp/| K[🏛️ Keycloak]
    N -->|alles andere| A[🏢 App]
    A -.->|Ausweise abholen,<br/>intern| K
    K --- D[(🗄️ keycloak-db)]
    T([💻 Admin-Laptop]) -->|SSH-Tunnel| K
    N -.-x|/idp/admin/ gesperrt| K
```

- Keycloak läuft als eigener Container neben der App, erreichbar unter
  `https://projekthfh.tech/idp/`.
- Davor steht **nginx**: Er verschlüsselt die Verbindung (HTTPS) und sperrt den
  Verwaltungsbereich nach außen.
- Die **Admin-Konsole** erreicht man nur über einen SSH-Tunnel:

  ```bash
  ssh -L 8080:localhost:8080 <benutzer>@<server>
  # dann im Browser: http://localhost:8080/idp/admin/
  ```

## Die wichtigste Regel: nur beim allerersten Start

Im Ordner `keycloak/` liegen zwei Dateien, die dieselben Einstellungen beschreiben:

| Datei | Wann sie wirkt |
|---|---|
| `realm-export.json` | **Nur beim allerersten Start**, wenn die Keycloak-Datenbank noch leer ist. Danach wird sie ignoriert. |
| `configure.sh` | Jederzeit. Überträgt die Einstellungen auf eine **bestehende** Keycloak-Installation und kann beliebig oft laufen. |

Im Bild: Die Realm-Datei ist das **Gründungsdokument** der Behörde. Ist die
Behörde einmal gegründet, ändert ein neues Gründungsdokument nichts mehr.
Änderungen laufen danach über die Verwaltung (Admin-Konsole) oder das Skript.

| Situation | Was zu tun ist |
|---|---|
| Normales Deployment (Push auf `main`) | Nichts. Die Einstellungen liegen in `keycloak-db`. |
| Einstellungen in der Realm-Datei geändert | `./keycloak/configure.sh` auf dem Server ausführen (und das Skript mitpflegen). |
| Neuer Server / leeres Volume | Schritte 1–7 in [BETRIEB.md](BETRIEB.md#server-inbetriebnahme), danach einmal `./keycloak/configure.sh`. |

```bash
cd /opt/pl2-hfh
./keycloak/configure.sh                 # fragt das Admin-Passwort ab
./keycloak/configure.sh --delete-demo   # entfernt zusätzlich ein altes Demo-Konto
./keycloak/configure.sh --enforce-pkce  # erst NACH dem Deploy der App-Version mit PKCE
```

Das Skript setzt Login-Schutz, Passwort-Regeln, Sprache, Sitzungsdauer,
Audit-Protokoll, Einmalcode-Pflicht, Rollen, Gruppen, das Login-Theme `hfh`
und den Login-Schutz im Realm `master`. Am Ende zeigt es die gesetzten Werte an.

Meldet `kcadm.sh` „No server specified“, ist die Anmeldung im Container
verloren gegangen (zum Beispiel nach einem Neustart). Dann neu anmelden:

```bash
docker compose exec keycloak /opt/keycloak/bin/kcadm.sh config credentials \
  --server http://localhost:8080/idp --realm master --user admin
```

Ebenfalls nur beim ersten Start übernommen: das Admin-Passwort und das
Datenbank-Passwort aus der `.env`. Werden sie später in der `.env` geändert,
ändert sich in Keycloak **nichts**, und Keycloak findet im schlimmsten Fall
seine eigene Datenbank nicht mehr.

**Nie im Repository:** Passwörter, das Client-Secret und echte Benutzerkonten.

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

## Ausweise (Tokens), PKCE und offene Punkte

Nach einem erfolgreichen Login stellt Keycloak drei digital unterschriebene
Dokumente aus. Die Unterschrift kann niemand fälschen: Die App erkennt sofort,
ob ein Ausweis wirklich von unserer Behörde stammt.

| | Ausweis | Frage, die er beantwortet | Gültigkeit |
|---|---|---|---|
| 🪪 | **ID-Token** | „Wer bist du?“ (Name, E-Mail) | einmalig beim Login |
| 🎟️ | **Access-Token** | „Was darfst du?“ (Rollen) | 5 Minuten |
| 🔄 | **Refresh-Token** | „Bitte verlängern“, ohne erneutes Passwort | so lange wie die Sitzung |

Unsere App liest Name, E-Mail und Rollen aus und merkt sie sich in einem
signierten Cookie für höchstens 8 Stunden.

PKCE ist im Client erzwungen: *Clients → pflege-finder → Settings →
Capability config → Require PKCE*. Eine Login-Anfrage ohne PKCE wird
abgelehnt.

Offene Punkte:
- Login mit dem HFH-Konto über einen Identity Provider ist geplant (Issue #52).
- „Passwort vergessen“ bleibt aus, bis ein E-Mail-Versand eingerichtet ist
  (Issue #53). Bis dahin setzt ein Admin das Passwort zurück.

## Häufige Aufgaben in der Admin-Konsole

Alle Wege beziehen sich auf den Realm **`hfh-pflege`** (oben links auswählen).

| Aufgabe | Weg |
|---|---|
| **Person anlegen** | *Users → Add user* → Benutzername, E-Mail, Name → *Create* → *Credentials → Set password* (Haken „Temporary“ an) |
| **Rechte vergeben** | *Users → Person → Groups → Join group* → `Lesend`, `Redaktion` oder `Admins` |
| **Passwort zurücksetzen** | *Users → Person → Credentials → Reset password* (Haken „Temporary“ an) |
| **Konto sperren** | *Users → Person* → Schalter *Enabled* aus |
| **Handy mit Authenticator verloren** | *Users → Person → Credentials* → Eintrag „OTP“ löschen; beim nächsten Login wird neu eingerichtet |
| **Gesperrtes Konto nach Fehlversuchen entsperren** | *Users → Person* → Hinweis „temporarily locked“ → entsperren |
| **Wer hat sich wann angemeldet?** | *Events → User events* |
| **Wer hat was geändert?** | *Events → Admin events* |

## Login-Theme und Gesundheitscheck

### Eigenes Login-Theme `hfh`

Die Login-Seite trägt die Farben der App (Ordner `keycloak/themes/hfh/`). Das
Theme ändert nur das Aussehen per CSS, Aufbau und Logik bleiben die von
Keycloak. Im Bild: Die Behörde bekommt einen neuen Anstrich, das Gebäude bleibt.

| Datei | Zweck |
|---|---|
| `keycloak/themes/hfh/login/theme.properties` | erbt vom Standard-Theme `keycloak.v2` |
| `keycloak/themes/hfh/login/resources/css/hfh.css` | Farben, Formen, Logo-Badge |
| `keycloak/themes/hfh/login/messages/messages_de.properties` | eigene deutsche Texte |

- Aktiv geschaltet über *Realm settings → Themes → Login theme: `hfh`* (oder
  `configure.sh`).
- Keycloak merkt sich Themes im Produktivbetrieb. Nach einer Änderung am Theme
  Keycloak neu starten: `docker compose --profile sso restart keycloak`.

### Gesundheitscheck

Docker fragt Keycloak alle 30 Sekunden, ob es bereit ist (`/idp/health/ready`
auf dem internen Port 9000, von außen nicht erreichbar).

```bash
docker compose ps keycloak    # "(healthy)" = alles in Ordnung
```

Steht dort `(unhealthy)` oder `Restarting`, hilft [Wenn etwas schiefgeht](#wenn-etwas-schiefgeht).

## Updates

Neue Keycloak-Versionen schlägt **Dependabot** automatisch als Pull Request vor.
Vor dem Mergen:

1. **Backup ziehen** ([BETRIEB.md](BETRIEB.md#datenbank-backups-und-wiederherstellung)).
2. Die Versionshinweise lesen: Bei großen Versionssprüngen (z. B. 26 → 27)
   ändern sich manchmal Einstellungen.
3. Mergen, Deploy abwarten, dann prüfen: `docker compose ps keycloak` zeigt
   `(healthy)`, Login in der App funktioniert, die Login-Seite sieht aus wie gewohnt.

Hinweis für später: Die Variablen `KEYCLOAK_ADMIN` und `KEYCLOAK_ADMIN_PASSWORD`
heißen seit Keycloak 26 eigentlich `KC_BOOTSTRAP_ADMIN_USERNAME` und
`KC_BOOTSTRAP_ADMIN_PASSWORD`. Die alten Namen funktionieren noch, sollten aber
vor einem künftigen Major-Update umbenannt werden.

## Wenn etwas schiefgeht

| Anzeichen | Ursache | Lösung |
|---|---|---|
| Keycloak startet ständig neu, Log: `password authentication failed for user "keycloak"` | `KEYCLOAK_DB_PASSWORD` in der `.env` passt nicht zur Datenbank | Passwort in der Datenbank an die `.env` angleichen (siehe unten) |
| App zeigt „keine Berechtigung“ oder eine leere Liste | Konto ist in keiner Gruppe | *Users → Person → Groups → Join group*, dann ab- und wieder anmelden |
| Admin-Konsole springt auf `https://projekthfh.tech/idp/admin/…` und zeigt 404 | Realm `master` leitet auf die öffentliche Adresse um | `frontendUrl` des Realms `master` auf den Tunnel setzen ([BETRIEB.md](BETRIEB.md#server-inbetriebnahme), Schritt 4) |
| `kcadm.sh`: „No server specified“ | Anmeldung im Container verloren | `kcadm.sh config credentials …` ([Erststart-Regel](#die-wichtigste-regel-nur-beim-allerersten-start)) |
| Login-Seite zeigt „Missing parameter: code_challenge_method“ | Ein Client ohne PKCE versucht sich anzumelden | Bei unserer App nicht zu erwarten; nur bei neuen Clients PKCE einbauen |
| Konto gesperrt nach Fehlversuchen | Schutz gegen Passwort-Raten | Wartezeit abwarten oder in der Konsole entsperren ([Admin-Konsole](#häufige-aufgaben-in-der-admin-konsole)) |

**Datenbank-Passwort angleichen** (Keycloak findet seine Datenbank nicht):

```bash
cd /opt/pl2-hfh
PW=$(grep '^KEYCLOAK_DB_PASSWORD=' .env | tail -n1 | cut -d= -f2-)
echo "ALTER USER keycloak PASSWORD :'pw';" | \
  docker exec -i pl2-hfh-keycloak-db-1 psql -U keycloak -d keycloak -v ON_ERROR_STOP=1 -v pw="$PW"
unset PW
docker compose --profile sso up -d keycloak
```

Das klappt, weil sich Befehle **innerhalb** des Datenbank-Containers ohne
Passwort anmelden dürfen. Danach den Wert im Passwortmanager festhalten.

**Wo welche Geheimnisse liegen:**

| Geheimnis | Ort | Zusätzlich sichern in |
|---|---|---|
| Admin-Passwort, `KEYCLOAK_DB_PASSWORD`, `APP_DB_PASSWORD`, `SECRET_KEY` | `/opt/pl2-hfh/.env` | Passwortmanager |
| Client-Secret (`OIDC_CLIENT_SECRET`) | `.env` und Keycloak | Passwortmanager |
| Persönliche Admin-Konten | Keycloak (Realm `master`) | jede Person selbst, mit Einmalcode |

## Glossar

| Begriff | Erklärung |
|---|---|
| **Admin-Konsole** | Die Verwaltungsoberfläche von Keycloak im Browser |
| **Audit / Events** | Protokoll von Anmeldungen und Änderungen |
| **Backup / Dump** | Eine Sicherungskopie der Datenbank als Datei, aus der sie wiederhergestellt werden kann |
| **Cronjob** | Ein Auftrag, den der Server automatisch zu festen Zeiten ausführt |
| **Healthcheck** | Regelmäßige automatische Frage „Bist du bereit?“ an einen Dienst |
| **Brute-Force-Schutz** | Sperre gegen massenhaftes Passwort-Raten |
| **Claim** | Ein einzelner Eintrag auf dem Ausweis, z. B. `email` oder `roles` |
| **Client** | Eine Anwendung, die Keycloak-Logins nutzt (bei uns `pflege-finder`) |
| **Client-Secret** | Das Passwort der App gegenüber Keycloak |
| **Identity Provider** | Ein fremder Login-Dienst, dem Keycloak vertraut (z. B. Microsoft-Konto der HFH) |
| **MFA / OTP** | Mehr-Faktor-Anmeldung; OTP ist ein 6-stelliger Einmalcode aus einer App |
| **OpenID Connect (OIDC)** | Der Standard, nach dem App und Keycloak miteinander sprechen |
| **PKCE** | Ein Einmal-Geheimnis pro Login, das abgefangene Codes wertlos macht |
| **Realm** | Ein abgeschlossener Bereich mit eigenen Benutzern und Regeln |
| **Required Action** | Eine Aufgabe, die beim nächsten Login erzwungen wird (z. B. Passwort ändern) |
| **Session** | Die Zeitspanne, in der man angemeldet bleibt |
| **SSO (Single Sign-On)** | Einmal anmelden, in mehreren Anwendungen eingeloggt sein |
| **Theme** | Das Aussehen der Login-Seite (Farben, Schrift, Logo) |
| **Token** | Ein digital unterschriebener Ausweis |

Offizielle Dokumentation: <https://www.keycloak.org/documentation>
