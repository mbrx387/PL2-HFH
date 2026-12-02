# Benutzerverwaltung in der App – Umbau auf Basis von PR #104

Stand: 2026-12-03 · Issues: #60 (Benutzerverwaltung über die Keycloak Admin API), #104 (PR von Inara)
· **Vorstellung: Freitag, 11.12.2026, auf PROD**

## Absicht

Admins der App sollen alle alltäglichen Kontoaufgaben **direkt in der App** erledigen. Heute braucht
man dafür die Keycloak-Admin-Konsole, die nur über einen SSH-Tunnel erreichbar ist. Die
Benutzerverwaltung wird bei der Vorstellung des Projekts vor den Professoren gezeigt; **Komfort
steht im Mittelpunkt**: flüssig, verständlich, vorzeigbar. Keycloak bleibt die einzige Stelle, an
der Konten gespeichert sind; die App spricht es über die Admin REST API mit dem Service Account
`pflege-finder-admin` an.

PR #104 bringt bereits gute Teile (Startpasswort vom Server, Schutz der Service-Accounts,
Feature-Schalter), aber auch eine Sitzungsprüfung bei jeder Anfrage, die aktive Nutzer nach
30 Minuten abmeldet und Keycloak bei jedem Seitenaufruf mit ~5 Anfragen belastet.

## Ziele

- Kein SSH-Tunnel mehr für Kontoaufgaben: anlegen, Gruppe ändern (auch Admins herabstufen),
  Name/E-Mail bearbeiten, Passwort zurücksetzen, OTP zurücksetzen, nach Fehlversuchen entsperren,
  Sitzungen beenden, deaktivieren/aktivieren, löschen.
- Admins dürfen auch andere Admins verwalten (Entscheidung: Variante A), mit zwei festen Regeln:
  1. keine Aktion am **eigenen** Konto (dafür gibt es „Mein Konto“ → Keycloak-Account-Konsole),
  2. der **letzte aktive Admin** kann nicht herabgestuft, deaktiviert oder gelöscht werden.
- Auf einen Blick sehen, wer die Ersteinrichtung abgeschlossen hat, wer gesperrt ist, wer
  deaktiviert ist und wann sich jemand zuletzt angemeldet hat.
- Nachvollziehbarkeit: jede Aktion steht in einem Protokoll in der App-Datenbank und ist auf der
  Seite sichtbar (Anforderung aus #60).
- Inaras Beitrag bleibt als ihr Commit auf `main` erhalten.

## Nicht-Ziele

- Keine Einladungs- oder Passwort-Mails (kommt mit #53, HFH-SMTP). Bis dahin: Startpasswort wird
  einmalig angezeigt und persönlich übergeben.
- Kein SSO mit HFH-Konten (#52).
- Keine Verwaltung des Realms `master` und keiner Keycloak-Einstellungen (Passwortregeln,
  Clients, Gruppen anlegen).
- Keine Selbstverwaltung des eigenen Kontos in der App (bleibt in der Keycloak-Account-Konsole).

## Anti-Ziele (wäre ein Fehlschlag, auch wenn es technisch funktioniert)

- Die App wird langsam oder unbenutzbar, wenn Keycloak kurz nicht erreichbar ist. Nur die
  Benutzerverwaltung darf dann ausfallen, nicht Verzeichnis, Datenpflege oder E-Mail.
- Aktive Nutzer werden zwischendurch abgemeldet oder sehen rohes JSON statt einer Seite.
- Der Service Account bekommt mehr Rechte als `view-users`, `manage-users`, `query-groups`
  (insbesondere kein `realm-admin`, kein `view-events`).
- Ein Passwort landet in einem Log, im Protokoll, in der URL oder im Browser-Cache.

## Rahmenbedingungen

- Keycloak 26.8.2, Realm `hfh-pflege`, Gruppen `Lesend`, `Redaktion`, `Admins` (feste Liste
  `GROUPS` in `app/keycloak_admin.py`). Passwortregel: `length(12) and notUsername and notEmail and
  passwordHistory(3)`. Brute-Force-Schutz: 5 Fehlversuche, vorübergehende Sperre (max. 900 s),
  keine Dauersperre. `ssoSessionIdleTimeout` = 1800 s.
- Service Account `service-account-pflege-finder-admin` hat genau `view-users`, `manage-users`,
  `query-groups` (`keycloak/configure.sh`). Auf PROD zusätzlich `query-users` – unschädlich.
- PROD läuft auf 2 GB RAM (Keycloak ~630 MB). Jede zusätzliche Keycloak-Anfrage pro Seitenaufruf
  zählt.
- Feature-Schalter `KEYCLOAK_ADMIN_ENABLED` (Default `false`, aus #104). Die App startet nicht,
  wenn er `true` ist, aber OIDC oder `KEYCLOAK_ADMIN_CLIENT_SECRET` fehlen. Auf INT fehlt
  `KEYCLOAK_ADMIN_CLIENT_SECRET` in der `.env` noch – vor dem Einschalten ergänzen.
- `main` ist geschützt: PR nötig, Pflicht-Checks `test` und `deploy-int / deploy` (strikt).
  Jeder Merge deployt automatisch auf PROD.
- App-Datenbank PostgreSQL; neue Tabellen werden wie `mail_history` beim Start mit Advisory-Lock
  angelegt (`ensure_…_table`-Muster in `app/mail_models.py`), keine Migrationswerkzeuge.
- Code-Stil wie im Repo: deutsche Kommentare/Meldungen, ASCII-Umschrift in Python-Strings
  (`ueber`), keine `# ANFANG/ENDE GEÄNDERT ISSUE`-Markierungen.

## Ansätze

1. **Alles in PR #104 weiterbauen.** Ein großer PR mit Fehlerbehebung, Backend, Protokoll und
   neuer Oberfläche. Schwer zu reviewen, nichts vorführbar, bis alles fertig ist.
2. **In drei Etappen, auf #104 aufbauend** (gewählt). Erst #104 reparieren und mergen, dann
   Backend erweitern, dann neue Oberfläche. Jede Etappe ist für sich lauffähig und vorführbar.
3. **Neu schreiben, #104 schließen.** Sauberster Code, verwirft aber Inaras brauchbare Arbeit und
   dauert länger.

Gewählt: **2**, weil schnell eine sichere Grundlage auf `main` liegt und die Oberfläche auf einem
geprüften Backend entsteht; wird die Zeit knapp, ist trotzdem schon etwas vorzeigbar.

Oberfläche: aus drei Entwürfen (Tabelle + Seitenleiste / Karten / Liste + Details) gewählt:
**Tabelle mit Seitenleiste zum Anlegen** (Layout A).

## Etappe 1 – PR #104 reparieren und mergen

Auf Inaras Branch (Unsere Entscheidung: wir pushen die Korrekturen als zusätzliche Commits auf
ihren Branch und bitten sie um Review; Squash-Merge mit ihr als Autorin).

Bleibt aus #104:
- `KEYCLOAK_ADMIN_ENABLED` inkl. Start-Prüfung und bedingtem Einbinden des Admin-Routers.
- Startpasswort serverseitig (`generate_password`), Antwort mit `Cache-Control: no-store`.
- Schutz technischer Konten (`is_service_account`, `managed_user`).
- Korrektur von `require_admin_session` (`return user`).
- Passwort-Reset-Endpunkt und Dialog (wird in Etappe 2/3 erweitert).

Ändert sich:
- **Keine Prüfung der Keycloak-*Sitzung* mehr** (weder in `LoginRequiredMiddleware` noch
  anderswo). Grund: Die App erneuert keine Tokens, daher läuft die Keycloak-Sitzung nach
  `ssoSessionIdleTimeout` (30 min) ab, auch bei aktiver Nutzung – das würde Admins mitten in der
  Arbeit abmelden. Stattdessen prüft `require_admin_session` bei **jedem `/api/admin/*`-Aufruf
  frisch in Keycloak**, ob das eigene Konto `enabled` ist und Mitglied von `Admins` (eine bis
  zwei Anfragen, nur bei Admin-Aufrufen). Wer kein Admin mehr ist, verliert die Admin-Rechte
  sofort. Normale Seiten lösen keine Keycloak-Anfrage aus.
- Konto nicht mehr aktiv/kein Admin → 403 mit verständlicher Meldung. Keycloak nicht erreichbar
  → 503 nur für die Admin-API; die Oberfläche zeigt einen Hinweis, der Rest der App läuft weiter.
- **Sofortiger Entzug in der ganzen App** (Entscheidung): siehe „Rechte-Widerruf“ unten. Gehört
  zu Etappe 1, weil schon die alten Aktionen (sperren, Gruppe ändern, Sitzungen beenden) sonst
  in der App wirkungslos bleiben.
- Seiten-Navigation mit ungültiger App-Sitzung führt immer zur Login-Weiterleitung, nie zu
  rohem JSON; `/api/*`-Aufrufe bekommen 401-JSON, und die Oberfläche bietet „Neu anmelden“ an.
- Passwort-Reset: Schlägt das anschließende Beenden der Sitzungen fehl, wird das neue Passwort
  **trotzdem angezeigt**, zusammen mit einer Warnung „Sitzungen konnten nicht beendet werden“.
- Alle `# ANFANG/ENDE …`-Markierungen und falsch eingerückten Kommentare entfernen.

### Rechte-Widerruf (sofort wirksam, ohne Keycloak-Anfrage pro Seite)
Die App-Datenbank bekommt eine Tabelle `user_access_revocation` (`user_id`, `revoked_at` UTC).
Jede Admin-Aktion, die Rechte wegnimmt oder ändert – deaktivieren, löschen, Gruppe ändern,
Sitzungen beenden, Passwort- und OTP-Reset –, setzt `revoked_at = jetzt` für das Zielkonto.
Beim Login speichert die App den Login-Zeitpunkt in der Sitzung. `LoginRequiredMiddleware`
vergleicht bei jeder geschützten Anfrage: Gibt es für den Nutzer ein `revoked_at` nach dem
Login-Zeitpunkt, wird die App-Sitzung gelöscht und die Person zum Login geleitet (Seiten) bzw.
bekommt 401 (API). Beim neuen Login gelten die aktuellen Keycloak-Gruppen. Eine indizierte
Abfrage pro Anfrage in der App-Datenbank, keine Keycloak-Anfrage. Ist die Datenbank nicht
erreichbar, funktioniert die App ohnehin nicht – kein zusätzlicher Ausfallpfad.
Hinweis für die Vorführung: deaktivieren → die Person ist im zweiten Fenster beim nächsten Klick
draußen.

Tests (zusätzlich zu Inaras):
- Seiten und `/api/centers` funktionieren, auch wenn Keycloak nicht erreichbar ist, und lösen
  keine Keycloak-Anfrage aus.
- Admin-API: eigenes Konto in Keycloak deaktiviert oder nicht mehr in `Admins` → 403;
  Keycloak weg → 503; nach mehr als 30 min ohne Neuanmeldung weiterhin nutzbar.
- Widerruf: nach `revoked_at` > Login-Zeit → Seite leitet zum Login, API 401; ältere Widerrufe
  (vor dem Login) wirken nicht.
- `create_user` gibt ein Startpasswort zurück (≥ 32 Zeichen, `no-store`) und sendet es mit
  `temporary: true` an Keycloak.
- Aktionen auf ein Service-Account-Konto → 403; Service-Accounts fehlen in der Liste.
- Passwort-Reset mit fehlschlagendem Logout → Passwort in der Antwort plus Warnhinweis.

## Etappe 2 – Backend erweitern

### Liste
`GET /api/admin/users` liefert pro Konto: `id`, `username`, `firstName`, `lastName`, `email`,
`group` (eine der drei oder `null`), `status`, `setup_pending` (Liste offener Schritte),
`last_login` (ISO-Zeit oder `null`), `is_self`, `can_manage` (false für eigenes Konto).

- Gruppen über die Mitgliederlisten der drei Gruppen ermitteln (`groups/{id}/members`), nicht
  pro Konto einzeln. Konten ohne App-Gruppe werden mit `group: null` mitgeliefert.
- `status`, in dieser Rangfolge: `deaktiviert` (enabled=false) → `gesperrt` (Brute-Force-Sperre
  aktiv) → `einrichtung_offen` (offene Required Actions wie `UPDATE_PASSWORD`, `CONFIGURE_TOTP`)
  → `aktiv`.
- `last_login`: Die App merkt sich selbst beim Login-Callback Zeitpunkt und Keycloak-ID in der
  App-Datenbank (Tabelle `user_last_login`). Kein `view-events`-Recht nötig. Wer sich nie über
  die App angemeldet hat, bekommt `null` („–“).
- Service-Accounts werden nie ausgeliefert.
- Leistungsziel: die Liste lädt bei 50 Konten in unter ~1 s auf PROD. Wie der Sperr-Status
  effizient ermittelt wird (parallel, begrenzt), entscheidet die Umsetzung.

### Aktionen
Alle Aktionen: frisch geprüfter Admin (siehe Etappe 1), CSRF-Token und Origin-Prüfung
(vorhandenes `check_csrf`), Ziel ist kein Service-Account und nicht das eigene Konto. Aktionen,
die Rechte ändern, setzen den Widerruf (siehe Etappe 1). „Gruppe ändern“ erlaubt auch „keine
Gruppe“ – das entzieht jeden Zugriff auf die App.

| Aktion | Endpunkt (Vorschlag) | Besonderheit |
|---|---|---|
| Anlegen | `POST /users` | Vorname optional, Benutzername, E-Mail, Gruppe; Startpasswort einmalig zurück; `CONFIGURE_TOTP` als Required Action |
| Gruppe ändern | `PUT /users/{id}/group` | auch Admins herabstufen; Schutz letzter Admin |
| Bearbeiten | `PATCH /users/{id}` | nur `firstName`, `lastName`, `email` |
| Passwort zurücksetzen | `POST /users/{id}/reset-password` | neues Startpasswort, Sitzungen beenden |
| OTP zurücksetzen | `POST /users/{id}/reset-otp` | OTP löschen, `CONFIGURE_TOTP` setzen, Sitzungen beenden |
| Entsperren | `POST /users/{id}/unlock` | Brute-Force-Sperre aufheben |
| Sitzungen beenden | `POST /users/{id}/logout` | |
| Deaktivieren/Aktivieren | `PUT /users/{id}/enabled` | Schutz letzter Admin; beim Deaktivieren Sitzungen beenden |
| Löschen | `DELETE /users/{id}` | Bestätigung durch Benutzername im Request-Body; Schutz letzter Admin |

Die Sperren aus #104 für Admin-Konten („nur in der Keycloak-Konsole“) entfallen; an ihre Stelle
tritt der Schutz des letzten aktiven Admins. „Letzter aktiver Admin“ = einziges Mitglied von
`Admins` mit `enabled=true`. Da der handelnde Admin selbst aktiv in `Admins` sein muss und sich
nicht selbst ändern darf, kann diese Regel praktisch nie greifen; sie bleibt als einfache
Sicherung (ein Test genügt). Gleichzeitige Aktionen zweier Admins (Race) nehmen wir in Kauf.

### Protokoll
Tabelle `user_admin_audit`: `id`, `created_at` (UTC), `actor_id`, `actor_username`, `action`,
`target_id`, `target_username`, `detail` (kurzer Text, z. B. „Redaktion → Admins“). **Nie
Passwörter.** Eintrag nach erfolgreicher Keycloak-Aktion; schlägt das Schreiben ins Protokoll fehl,
wird die Aktion trotzdem als erfolgreich gemeldet und der Fehler geloggt.
`GET /api/admin/audit?limit=50&before=<id>` liefert die neuesten Einträge.

## Etappe 3 – Oberfläche (Layout A)

Ersetzt den heutigen Bereich „Benutzer“ in `app/templates/index.html` / `app/static/js/main.js`,
in den vorhandenen Farben und Abständen (`app/static/css/style.css`, Tokens wie `--accent-dark`).

- **Kopf:** Titel „Benutzer“, Knopf „+ Benutzer anlegen“.
- **Filter-Chips mit Anzahl:** Alle · Admins · Redaktion · Lesend · ⚠ Einrichtung offen ·
  Gesperrt (nur wenn > 0). Daneben die Suche (Name, Benutzername, E-Mail).
- **Tabelle:** Name (Vorname groß, Benutzername klein darunter) · Gruppe (Abzeichen) · Status
  (farbiges Abzeichen: Aktiv grün, Einrichtung offen gelb, Gesperrt rot, Deaktiviert grau) ·
  Zuletzt angemeldet (relativ, z. B. „heute“, „vor 3 Tagen“) · „⋯“. Eigene Zeile markiert
  („Du“), ohne Aktionen, mit Link „Mein Konto“.
- **„⋯“-Menü:** Gruppe ändern, Bearbeiten, Passwort zurücksetzen, OTP zurücksetzen, Entsperren
  (nur wenn gesperrt), Sitzungen beenden, Deaktivieren/Aktivieren, Löschen (rot, unten).
  Per Tastatur bedienbar.
- **Rückfragen:** Passwort/OTP: „Identität von <Name> geprüft?“. Herabstufen, Deaktivieren:
  einfache Bestätigung. Löschen: Benutzernamen eintippen.
- **Seitenleiste „Neuer Benutzer“:** Vorname, Benutzername, E-Mail, Gruppe; Liste bleibt sichtbar.
  Auf Handybreite wird sie zur ganzen Ansicht.
- **Startpasswort-Dialog:** Passwort groß, Knopf „Kopieren“, Hinweis „wird nur jetzt angezeigt –
  persönlich übergeben“. Feld beim Schließen leeren.
- **Protokoll:** unter der Tabelle, die letzten 20 Einträge, „Weitere laden“.
- **Rückmeldungen** als kurze Erfolg-/Fehlermeldung; bei 401 „Bitte neu anmelden“ mit Login-Link.
- **Leere und Fehlerzustände:** Keycloak nicht erreichbar → Hinweis in der Benutzer-Ansicht, Rest
  der App unberührt.

Tests: API-Tests für jede Aktion inkl. Regeln (eigenes Konto, letzter Admin, Service-Account,
CSRF). Die vorhandene E2E-Suite um einen Durchlauf „Benutzer anlegen → Startpasswort sichtbar →
Gruppe ändern → löschen“ gegen eine nachgebildete Admin-API ergänzen (Umsetzung entscheidet, wie).

## Zeitplan und Inbetriebnahme

Vorstellung am **Fr 11.12.2026 auf PROD**. Ziel: alles bis **Mi 09.12.** auf PROD, Do 10.12.
zum Durchspielen.

| Wann (Ziel) | Was |
|---|---|
| Do 03.–Fr 04.12. | Etappe 1 gemergt; auf **INT** `KEYCLOAK_ADMIN_ENABLED=true` |
| bis Mo 07.12. | Etappe 2 gemergt, auf INT getestet |
| bis Mi 09.12. | Etappe 3 gemergt; auf **PROD** `KEYCLOAK_ADMIN_ENABLED=true` |
| Do 10.12. | Probedurchlauf auf PROD mit den Demo-Konten |

Auf PROD bleibt der Schalter bis Etappe 3 **aus** – die alte Oberfläche mit den Sperren aus #104
ist dort nie live. Da Etappe 2 nur auf INT zu sehen ist, darf sie die alte Oberfläche zeitweise
brechen, solange `test` und `e2e` grün sind (e2e läuft ohne `KEYCLOAK_ADMIN_ENABLED`).

Wird es knapp, fällt in dieser Reihenfolge weg (kommt nach der Vorstellung): E2E-Durchlauf
Benutzerverwaltung → „Weitere laden“ im Protokoll → Name/E-Mail bearbeiten → „zuletzt
angemeldet“.

1. INT: `KEYCLOAK_ADMIN_CLIENT_SECRET` in `.env` ergänzen (Secret aus der INT-Keycloak-Konsole),
   `KEYCLOAK_ADMIN_ENABLED=true`, App neu starten.
2. PROD (nach Etappe 3): Secret ist vorhanden; Rechte des Service Accounts prüfen;
   `KEYCLOAK_ADMIN_ENABLED=true`.
3. Rollen-Test mit den Demo-Konten `user-lesend`, `user-redaktion`, `user-admin`: Menüpunkt
   „Benutzer“ nur für Admins sichtbar, Admin-API für andere 403; deaktivieren im zweiten Fenster
   wirkt sofort.

## Offen für die Umsetzung

- Effiziente Ermittlung des Sperr-Status in der Liste.
- Genaue Gestaltung des „⋯“-Menüs (Popover vs. Dropdown), solange tastaturbedienbar.
- Aufteilung von `app/routers/admin.py` in kleinere Module, falls es zu groß wird.
- Ob Etappe 2 und 3 je ein PR oder mehrere kleinere PRs werden.
