<!--
Autor: Adrian
Dokumentation und Handout zu Arbeitspaket 5 (Issue #20): E-Mail-Kommunikationsmodul,
Versandhistorie und Versandbestaetigung. Ziel, Umsetzung, Entscheidungen, Beitraege,
Tests und Grenzen.
-->

# AP5: E-Mail-Kommunikationsmodul und Versandhistorie

**Autor:** Adrian

**Projekt:** PL2-HFH – Pflegezentren-Finder ([github.com/mbrx387/PL2-HFH](https://github.com/mbrx387/PL2-HFH))

**Bezug:** Issue #20 „E-Mail-Kommunikationsmodul & Historisierung“ · Pull Requests #47, #83, #96

**Stand:** 29.11.2026

Dieses Dokument beschreibt das E-Mail-Modul des Pflegezentren-Finders: wie
E-Mails an ausgewählte Pflegeeinrichtungen vorbereitet werden, warum der Server
selbst keine E-Mail versendet und wie jede Übergabe dokumentiert und ausgewertet
wird. Es dient zugleich als Handout zu Arbeitspaket 5 und weist aus, wer welche
Teilleistung erbracht hat ([Abschnitt 5](#5-beiträge-und-nachweise)). Alle
Aussagen beziehen sich auf den Umsetzungsstand im Repository.

---

## Inhalt

1. [Kurzfassung](#1-kurzfassung)
2. [Anforderungen und Umsetzung](#2-anforderungen-und-umsetzung)
3. [Bedienung](#3-bedienung)
4. [Ablauf einer E-Mail](#4-ablauf-einer-e-mail)
5. [Beiträge und Nachweise](#5-beiträge-und-nachweise)
6. [Technische Entscheidungen](#6-technische-entscheidungen)
7. [Dateien](#7-dateien)
8. [Schnittstelle (API)](#8-schnittstelle-api)
9. [Datenbank und Migration](#9-datenbank-und-migration)
10. [Datenschutz](#10-datenschutz)
11. [Tests](#11-tests)
12. [Grenzen und Ausblick](#12-grenzen-und-ausblick)
13. [Begriffe](#13-begriffe)

---

## 1. Kurzfassung

AP5 ergänzt den Pflegezentren-Finder um eine E-Mail-Funktion. Die Nutzerin oder
der Nutzer wählt Einrichtungen einzeln oder über Filter aus. Die Anwendung
ermittelt die E-Mail-Adressen selbst aus der Datenbank und teilt sie in E-Mails
mit höchstens 20 Empfängern im BCC auf. Jede E-Mail wird im eigenen
Mailprogramm geöffnet; der Server versendet nichts. Jede Übergabe wird in der
**Versandhistorie** gespeichert, lässt sich nach Zeit und Region auswerten und
kann anschließend als „versendet“ oder „nicht versendet“ bestätigt werden.

**Eigener Anteil (Adrian):**

- Konzept und Backend des E-Mail-Moduls mit Historie, Tests und Dokumentation (PR #47)
- Korrektur von PR #83, damit die automatischen Tests wieder liefen (Commit `811627f`)
- Versandbestätigung, Auswertung nach Zeit und Region, Detailansicht (PR #96)
- Dieses Dokument

---

## 2. Anforderungen und Umsetzung

Grundlage sind die Detailanforderungen PL2, Abschnitt „E-Mail-Funktionen“.

| Anforderung | Umsetzung |
| --- | --- |
| Automatische Übernahme der E-Mail-Adressen aus der Datenbank | Der Browser übermittelt nur Einrichtungs-IDs oder Filter. Der Server liest die Adressen aus `centers.email`. Felder mit mehreren Adressen (`a@x.de; b@x.de`) werden aufgeteilt. |
| Auswahl einzelner oder mehrerer Empfänger | Auswahl einzelner Einrichtungen per Häkchen oder aller Treffer der aktuellen Filter (Suche, Bundesland, Angebot), auch über die angezeigten Seiten hinaus. |
| Versand über Mailserver oder Mail-Client, als BCC | `mailto:`-Link ausschließlich mit `bcc=`. Höchstens 20 Adressen und 1.800 Zeichen Linklänge je E-Mail. Jeder Teil wird nur durch einen eigenen Klick geöffnet. |
| Historisierung inklusive Anzahl der Empfänger | Je Übergabe: Zeitpunkt, Betreff, Text, BCC-Adressen, Anzahl, Teil *n/m*, Bundesländer und angemeldete Person. |
| Dokumentation versendeter Nachrichten | Ansicht **Versandhistorie** mit Detailansicht (Nachrichtentext, Empfänger, Bundesländer, Person), Suche in Betreff und Text sowie **Versandbestätigung**. |
| Dimensionen Zeit (Kalenderjahr, Quartal, Monat) und Region (Bundesland, Kreis) | Filter nach Jahr, Quartal und Monat sowie nach Bundesland. Über der Tabelle stehen Anzahl der Übergaben und Summe der Empfänger im Filter. Der Kreis ist in den Einrichtungsdaten nicht enthalten (siehe [Abschnitt 12](#12-grenzen-und-ausblick)). |

Doppelte Adressen werden unabhängig von Groß- und Kleinschreibung nur einmal
berücksichtigt. Einrichtungen ohne gültige Adresse werden übersprungen und in
der Vorschau gezählt.

---

## 3. Bedienung

1. **Einrichtungen:** Einrichtungen anhaken oder nur Filter setzen (Suchbegriff,
   Angebot, Bundesland). Angehakte Einrichtungen haben Vorrang; ohne Auswahl
   gelten alle Treffer der Filter.
2. **E-Mail-Zentrale:** Betreff (Pflichtfeld) und Nachricht eingeben, dann
   „E-Mail vorbereiten“. Angezeigt wird, wie viele Empfänger auf wie viele
   Teile verteilt werden.
3. **Übergabe:** Für jeden Teil gibt es die Schaltfläche „Teil n öffnen
   (x Empfänger)“. Ein Klick öffnet das Mailprogramm mit diesem Teil im BCC und
   legt einen Eintrag in der Versandhistorie an. Das Absenden erfolgt im
   Mailprogramm.
4. **Versandbestätigung:** In der Versandhistorie wird der Eintrag nach dem
   Senden als „Versendet“ oder „Nicht versendet“ markiert; „Zurücksetzen“ macht
   dies rückgängig. Die Zahl der noch nicht bestätigten Einträge steht über der
   Tabelle.
5. **Auswertung:** Filter nach Jahr und Zeitraum (Quartal oder Monat),
   Bundesland, Versandstatus sowie Suche in Betreff und Text. „Details anzeigen“
   blendet Nachricht, Empfänger, Bundesländer und Person ein. Es werden jeweils
   50 Einträge geladen; „Weitere Einträge laden“ ergänzt die nächsten.

**Beispiel (Datenbestand November 2026):** Für Bremen liefert die Suche 30
Einrichtungen. Nach Prüfung und Entfernung doppelter Adressen verbleiben 29
Empfänger, die auf zwei Teile (20 und 9 Empfänger) verteilt werden.

---

## 4. Ablauf einer E-Mail

```
 Browser                       Server (FastAPI)               Datenbank
 -------                       ----------------               ---------
 1) "E-Mail vorbereiten"
    IDs oder Filter  -------->  liest Adressen, prüft,  <---  centers
                                entfernt Doppelte,
                                teilt in Teile (max. 20)
    Teile + signierter  <-----  (noch kein Eintrag)
    Übergabe-Token

 2) Klick "Teil 1 öffnen"
    Übergabe-Token   -------->  prüft Signatur und Alter,
                                schreibt genau 1 Eintrag  --> mail_history
    mailto:-Link     <-------
    -> Mailprogramm öffnet sich, Adressen stehen im BCC
    -> Absenden durch die Person im Mailprogramm

 3) Versandhistorie
    "Versendet"      -------->  speichert Markierung,     --> mail_history
                                Zeitpunkt und Person
```

Das Übergabe-Token enthält Adressen, Betreff und Text als unveränderliche
Momentaufnahme. Es ist mit dem `SECRET_KEY` der Anwendung signiert und eine
Stunde gültig. Adressen oder Text können zwischen Schritt 1 und 2 daher nicht
verändert werden.

---

## 5. Beiträge und Nachweise

| Teilleistung | Person | Nachweis |
| --- | --- | --- |
| Konzept (mailto, BCC-Aufteilung, Historie). Backend: Adressermittlung, Prüfung und Aufteilung, signierte Übergabe, Tabelle `mail_history` mit Migration beim Start, Schnittstelle `/api/mail…`. Tests mit SQLite und PostgreSQL. Dokumentation. | Adrian | PR #47 (30.10.2026), in PR #83 übernommen |
| Anbindung der neuen Oberfläche an AP5 (E-Mail-Zentrale mit Teilen, Versandhistorie; Seitenlayout aus dem Frontend-Design, PR #58), Rollenprüfung (`read_centers`), Zusammenführung nach `main` | Inaara | PR #83, gemergt am 21.11.2026 |
| Abstimmung mit Prof. Waage: Versand über das eigene Mailprogramm genügt, Versandbestätigung als optionaler Wunsch | Inaara (Fragen vorbereitet von Adrian) | 20.11.2026 |
| Korrektur von PR #83: zwei Syntaxfehler, die die Tests blockierten, sowie Tests für die Rollen | Adrian | Commit `811627f` (20.11.2026) |
| Versandbestätigung: Schaltflächen, Zähler, Schnittstelle, automatische Datenbankmigration, Tests | Adrian | PR #96 (28.11.2026) |
| Auswertung der Historie nach Zeit (Jahr, Quartal, Monat) und Region (Bundesland), Summe der Empfänger, Detailansicht, Suche, „Weitere Einträge laden“, Tests, Überarbeitung dieses Dokuments | Adrian | PR #96 (28.11.2026) |
| Anpassung eines E2E-Tests an die neue Versandhistorie | Nico | Commit `bc56087` (28.11.2026) in PR #96 |

---

## 6. Technische Entscheidungen

| Entscheidung | Alternative | Begründung |
| --- | --- | --- |
| Versand über das **eigene Mailprogramm** (`mailto:`) | Versand über einen Mailserver (SMTP) | Entspricht der Vorgabe „über die eigene Standardmailbox“. Der Server benötigt keine Mail-Zugangsdaten und kann nicht zum Spam-Versand missbraucht werden. Von Prof. Waage am 20.11.2026 als ausreichend bestätigt. |
| **Ausschließlich BCC** | Adressen in „An“ oder „CC“ | Datenschutz: Die Einrichtungen sehen die übrigen Empfänger nicht. |
| **Höchstens 20 Adressen und 1.800 Zeichen** je E-Mail | Alle Adressen in einer E-Mail | Mailprogramme kürzen zu lange `mailto:`-Links (Outlook ab etwa 2.000 Zeichen); E-Mails mit sehr vielen Empfängern werden häufiger als Spam eingestuft. Kleine Teile lassen sich vor dem Versand besser prüfen. |
| **Adressermittlung auf dem Server** | Übermittlung der Adressen durch den Browser | Über die Oberfläche können keine fremden Adressen eingeschleust werden. Unbekannte Felder werden abgelehnt. |
| Eintrag gilt als **„übergeben“**, Versand wird **manuell bestätigt** | Eintrag sofort als „versendet“ speichern | Bei `mailto:` kann eine Webanwendung den tatsächlichen Versand nicht feststellen. Dokumentiert wird nur, was bekannt ist. Die manuelle Bestätigung geht auf einen Wunsch von Prof. Waage zurück (20.11.2026). |
| **Ein Eintrag je Klick** | Eintrag bereits beim Vorbereiten | Die Historie enthält nur tatsächlich übergebene E-Mails. Ein doppelter Klick erzeugt keinen doppelten Eintrag. |
| **Migration beim App-Start** mit Datenbanksperre | Nur SQL-Datei in `db/init/` | Die SQL-Dateien werden nur bei einer neuen, leeren Datenbank ausgeführt; die Produktivdatenbank enthält bereits Daten. Die Sperre verhindert, dass gleichzeitig startende Worker abbrechen (im Test ohne Sperre: bis zu 7 von 8 Abbrüche). Das Muster wird inzwischen auch für Issue #85 verwendet (`app/maintenance.py`). |
| **Aufteilung von Feldern mit mehreren Adressen** | Nur die erste Adresse verwenden | Im Datenbestand enthalten 570 von 3.806 Einrichtungen mit Adresse (15 %) mehrere Adressen in einem Feld. Ohne Aufteilung entstünden ungültige Links. |

---

## 7. Dateien

| Datei | Aufgabe |
| --- | --- |
| `app/mail_service.py` | Adressermittlung, Prüfung, Entfernung von Duplikaten, Aufteilung, Aufbau des `mailto:`-Links |
| `app/routers/mail.py` | Schnittstelle: Vorbereitung, Übergabe, Historie, Versandbestätigung |
| `app/mail_models.py` | Tabelle `mail_history`, Anlegen und Ergänzen beim Start |
| `app/mail_schemas.py` | Validierung aller Ein- und Ausgaben der Schnittstelle |
| `app/config.py` | Grenzwerte `MAIL_BCC_BATCH_SIZE` (20) und `MAIL_MAX_MAILTO_LENGTH` (1.800) |
| `db/init/002_create_mail_history.sql` | Tabelle für neue, leere Datenbanken |
| `app/templates/index.html`, `app/static/js/main.js`, `app/static/css/style.css` | Oberfläche: E-Mail-Zentrale und Versandhistorie |
| `tests/test_mail.py`, `tests/test_mail_postgres.py` | Automatische Tests (siehe [Abschnitt 11](#11-tests)) |
| `docs/AP5_EMAIL_HISTORY.md` | Dieses Dokument |

---

## 8. Schnittstelle (API)

Alle Endpunkte liegen unter `/api` und erfordern eine Anmeldung sowie die
Berechtigung `read_centers` (Rollen reader, editor, admin).

| Endpunkt | Zweck |
| --- | --- |
| `POST /api/mail/prepare` | Empfänger ermitteln und aufteilen. Antwort: Zähler und je Teil `number`, `recipient_count`, `bundeslaender`, `handoff_token`. Es wird noch nichts gespeichert. |
| `POST /api/mail/handoff` | Token prüfen, genau einen Historieneintrag schreiben, `mailto_url` zurückgeben. Ein wiederholt gesendetes Token erzeugt keinen zweiten Eintrag. |
| `GET /api/mail-history` | Historie, neueste zuerst. Parameter: `limit` (1–200), `offset`, `year`, `quarter` (1–4) oder `month` (1–12, jeweils nur mit `year`), `bundesland` (z. B. `HB`), `search`, `campaign_id`, `delivery` (`open`, `sent`, `not_sent`). Antwort: `total`, `recipient_total` (Summe der Empfänger im Filter), `items`. |
| `PUT /api/mail-history/{id}/delivery` | Versandbestätigung: `{"delivery_status": "sent"}`, `"not_sent"` oder `null` (zurücksetzen). Zeitpunkt und Person werden gespeichert. |

Beispiel für `prepare`:

```json
{"filters": {"bundesland": "HB"}, "subject": "Einladung", "body": "Guten Tag"}
```

Alternativ mit ausgewählten Einrichtungen: `{"center_ids": [10, 30], "subject": "Einladung"}`.
Unbekannte Felder werden mit Status 422 abgelehnt, unbekannte
Historieneinträge mit 404. Das Token ist signiert, aber nicht verschlüsselt und
darf daher nicht in Logs oder URLs abgelegt werden.

---

## 9. Datenbank und Migration

AP5 nutzt die vorhandene PostgreSQL-Datenbank `app-db`. Es gibt keine zweite
Datenbank, kein zusätzliches Volume und keine Änderung an `centers`, `services`
oder `center_services`. Die Spalten sind in
[DATENBANKSCHEMA.md](DATENBANKSCHEMA.md#mail_history-ap5) beschrieben.

- **Neue, leere Datenbank:** `db/init/002_create_mail_history.sql` legt die Tabelle an.
- **Bestehende Datenbank:** Docker führt `db/init/` dort nicht erneut aus.
  Die Anwendung legt die Tabelle daher beim Start an, falls sie fehlt
  (`ensure_mail_history_table`). Fehlen nur die drei Spalten der
  Versandbestätigung, werden sie per `ALTER TABLE … ADD COLUMN` samt
  Prüfregel ergänzt. Vorhandene Einträge bleiben erhalten und gelten als offen.
- Beide Schritte laufen unter einer PostgreSQL-Sperre (`pg_advisory_xact_lock`).
- Fehlen Kernspalten (veraltete oder unbekannte Tabelle), bricht der Start mit
  einer eindeutigen Fehlermeldung ab.
- Prüfregeln (CHECK) in der Datenbank: höchstens 20 Empfänger je Eintrag,
  Status stets `handoff_attempted`, Versandmarkierung nur leer, `sent` oder `not_sent`.
- Eine Rücknahme erfolgt über einen Code-Rollback; die zusätzlichen Spalten
  beeinträchtigen die vorherige Version nicht. Volumes werden nicht gelöscht.

---

## 10. Datenschutz

Die Historie speichert E-Mail-Adressen (teilweise personenbezogen, z. B.
`vorname.nachname@…`), Nachrichtentexte und die angemeldete Person.

- **Zugriff:** Alle angemeldeten Rollen (reader, editor, admin) dürfen die
  Historie lesen und Einträge markieren. Eine Einschränkung regelt das
  Rechtekonzept des Teams.
- **Aufbewahrung:** Eine automatische Löschung ist noch nicht umgesetzt. Die
  Frist (z. B. 12 Monate) ist mit den Projektverantwortlichen festzulegen.
- Nachrichtentexte sollen keine sensiblen Daten über Pflegebedürftige enthalten.

---

## 11. Tests

```sh
ruff check .
pytest -q
node --check app/static/js/main.js
```

Zusätzlich gegen eine echte PostgreSQL-Datenbank (nur eine Testdatenbank, deren
Name „test“ enthält; die Tests arbeiten in einem temporären Schema):

```sh
export AP5_TEST_POSTGRES_URL=postgresql+psycopg://pl2:PASSWORT@localhost:5432/pflegedb_test
pytest -q tests/test_mail_postgres.py
```

Geprüft werden unter anderem:

- Aufteilung in Teile (20 Adressen, Linklänge), ausschließlich BCC, Duplikate,
  Felder mit mehreren Adressen, ungültige Adressen
- genau ein Eintrag je Übergabe, auch bei doppeltem Klick; veränderte oder
  gefälschte Tokens werden abgelehnt
- Filter der Historie: Jahr, Quartal und Monat (einschließlich Grenzen wie
  31.03./01.04.), Bundesland, Suche, Versandstatus; Summe der Empfänger
- Versandbestätigung setzen und zurücksetzen, ungültige Werte (422),
  unbekannte Einträge (404)
- Rollen: kein Zugriff ohne passende Rolle; die markierende Person wird gespeichert
- PostgreSQL 16: acht gleichzeitig startende Worker, identisches Schema aus
  SQL-Datei und Migration, Ergänzung einer bestehenden Tabelle ohne
  Datenverlust, Prüfregeln der Datenbank

**Ergebnis (28.11.2026):** ruff ohne Befund; 165 Tests bestanden, 14 übersprungen
(benötigen PostgreSQL); mit PostgreSQL 16 alle 14 übersprungenen Tests
bestanden; Browser-Test der Versandhistorie mit 55 Einträgen (Filter, Details,
Bestätigung, Nachladen, mobile Ansicht) ohne Fehler. Die E2E-Tests (siehe
[e2e/README.md](../e2e/README.md)) laufen in GitHub Actions bei jedem Pull
Request, der die Anwendung ändert.

---

## 12. Grenzen und Ausblick

- **Tatsächlicher Versand nicht automatisch feststellbar:** Bei `mailto:` ist das
  technisch nicht möglich. Die manuelle Bestätigung kann vergessen werden; der
  Zähler „noch nicht bestätigt“ und der Filter „Noch offen“ unterstützen dabei.
- **Sehr große Auswahlen:** Bundesweit ergeben sich rund 4.400 Adressen und
  damit über 200 einzelne E-Mails. Technisch korrekt, fachlich selten sinnvoll;
  empfohlen wird eine Eingrenzung nach Bundesland oder Angebot.
- **Kreis als Region:** Die Einrichtungsdaten enthalten kein Feld für den Kreis.
  Die Historie filtert daher nur nach Bundesland. Mit einem Kreisfeld in den
  Daten ließe sich die Auswertung analog erweitern.
- **Zeitgrenzen in UTC:** Monat und Quartal werden in UTC abgegrenzt. Eine
  Übergabe kurz nach Mitternacht deutscher Zeit am Monatsersten zählt noch zum
  Vormonat.
- **Löschfrist:** Für die Historie noch nicht festgelegt (Datenschutz).
- **Mailprogramme:** Weitere Tests mit Outlook, Thunderbird und Apple Mail sind
  sinnvoll, ausschließlich mit eigenen Testadressen.
- **Mögliche Erweiterung:** Versand über einen Mailserver der Hochschule mit
  Zustellbestätigung; von Prof. Waage ausdrücklich nicht gefordert.

---

## 13. Begriffe

| Begriff | Bedeutung |
| --- | --- |
| BCC | Blindkopie. Empfänger im BCC sehen die übrigen Empfänger nicht. |
| `mailto:`-Link | Link, der das Standard-Mailprogramm mit Empfängern, Betreff und Text öffnet. |
| Teil | Eine E-Mail mit höchstens 20 Empfängern; größere Auswahlen bestehen aus mehreren Teilen. |
| Übergabe | Öffnen des Mailprogramms durch die Anwendung; wird in der Historie gespeichert. |
| Versandbestätigung | Nachträgliche Markierung „Versendet“ oder „Nicht versendet“. |
| Token | Signierter Datensatz, dessen Signatur Veränderungen erkennbar macht. |
| Migration | Änderung am Datenbankschema, hier das Anlegen der Tabelle oder neuer Spalten. |
| Advisory Lock | PostgreSQL-Sperre, die sicherstellt, dass nur ein Prozess die Migration ausführt. |
| Worker | Einer von mehreren parallel laufenden Anwendungsprozessen (Gunicorn). |
| Rolle / Berechtigung | Aus Keycloak: reader („Lesend“), editor („Redaktion“), admin („Admins“). Die Mail-Funktionen erfordern `read_centers`. |
