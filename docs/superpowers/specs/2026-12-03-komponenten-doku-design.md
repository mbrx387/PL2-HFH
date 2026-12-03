# Design: Komponenten-Doku als bildliche Übersicht

Stand: 2026-12-03 · Branch: `docs/komponenten-uebersicht` (von `main`)

## Absicht und Warum

Die READMEs im Repo (`README.md`, `keycloak/README.md`, `nginx/README.md`)
sind heute Mischungen aus Erklärung und Betriebshandbuch (je ~500 Zeilen).
`app/` hat gar keine README. Wer nur verstehen will, *was* eine Komponente
fachlich tut und *warum* wir sie haben, muss sich durch Backups, certbot-
Einrichtung und Umgebungsvariablen lesen.

**Zielgruppe der READMEs:** Leute, die grundlegend verstehen wollen, wie eine
technische Komponente fachlich funktioniert und welchen Vorteil sie bringt.
Sie wollen die Komponente **nicht** in voller Komplexität verstehen oder
betreiben können. Alles Technische (Betrieb, Einrichtung, Fehlersuche,
Code-Details) gehört nach `docs/`.

## Ziele

- Jede der vier READMEs beantwortet bildlich und in Alltagssprache:
  **Was macht die Komponente?** und **Was haben wir davon?**
- Ein **gemeinsames Bild für alle vier**: der Server als Gebäude.
  Das Haupt-README zeigt das ganze Gebäude, jede Unter-README erklärt einen
  Raum daraus.
- Kein technischer Inhalt geht verloren: er zieht nach `docs/` um.
- Bestehende Verweise auf die READMEs (Code-Kommentare, Workflows, docs)
  zeigen danach auf die richtige Stelle.

## Nicht-Ziele

- Keine inhaltliche Überarbeitung der Technik-Inhalte. Sie werden verschoben
  und nur so weit angepasst, dass sie für sich allein lesbar sind
  (Überschriften, Verweise, Dubletten zusammenführen).
- Keine Änderung an Code oder Konfiguration außer an Textstellen (Kommentare,
  Fehlermeldungen, `echo`-Ausgaben), die auf README-Abschnitte verweisen.
- `docs/erklaerung.html` (veraltet, Stand PR #50) wird nicht angefasst.
- `e2e/README.md` und die übrigen `docs/*.md` bleiben, wie sie sind (außer
  Link-Korrekturen).

## Anti-Ziele (wäre ein Fehlschlag, auch wenn es „fertig“ ist)

- Eine README, die wieder in Umgebungsvariablen, Befehle, Dateipfade oder
  Portnummern abtaucht.
- Vier verschiedene Bildwelten, die nicht zusammenpassen.
- Betriebswissen, das beim Umzug verschwindet (z. B. Restore-Anleitung,
  „nur beim allerersten Start“-Regel von Keycloak, certbot-Fallstricke).
- Tote Links oder tote Anker nach dem Umbau.

## Das gemeinsame Bild

```
🏢 Unser Gebäude (Server)
 ├─ 🛎️  Empfang ............ nginx      einzige Tür nach draußen, öffnet versiegelte Briefe (HTTPS),
 │                                       schickt Besucher in die richtige Abteilung, zählt Klingeln
 ├─ 🪪  Ausweisstelle ...... Keycloak   prüft, wer jemand ist, stellt Ausweise mit Berechtigungen aus
 ├─ 🗂️  Fachabteilung ...... App        Pflegestellen suchen, pflegen, E-Mails vorbereiten, Historie
 └─ 🗄️  Archiv ............. Datenbank  bewahrt Einrichtungen und Mail-Historie auf
     📦 Lieferant (wöchentlich) ........ Datenimport aus GetDataFromAPI legt neue Akten ins Archiv
```

Begriffe aus dem Bild werden in allen vier READMEs gleich verwendet. Die
bestehenden Vergleiche werden angeglichen:
- nginx: „Empfang im Bürogebäude“ bleibt (passt schon).
- Keycloak: aus „Ausweisbehörde + Pförtner an der App“ wird die
  „Ausweisstelle im selben Gebäude“; die Fachabteilung prüft den Ausweis.
  Das Bildwörterbuch (Realm, Client, Rolle, Token …) bleibt, weil es
  fachlich erklärt.
- App: „Fachabteilung“, Rollen als „Lesend / Redaktion / Admins“ (wie die
  Keycloak-Gruppen).

## Aufbau jeder README

Rahmen, keine starre Schablone:

1. Titel mit Bild-Rolle, z. B. „nginx – der Empfang unseres Gebäudes“
2. **Ein Bild als Einstieg** (Mermaid): wo steht die Komponente im Gebäude
3. **Der Vergleich aus dem Alltag** (Tabelle „Im Gebäude | Bei uns“ oder
   kurze Aufzählung)
4. **Was macht sie?** Fachlich, ein bis zwei Abläufe als Mermaid
   (z. B. „Der Weg einer Anfrage“, „Der Login Schritt für Schritt“)
5. **Was bringt sie uns?** Vorteile in Alltagssprache
6. **Zusammenspiel** mit den anderen Räumen (kurz, mit Link auf die
   jeweilige README)
7. **Mehr Technik:** genau ein Verweis auf die zugehörige `docs/`-Datei

Länge: Richtwert 80–150 Zeilen. Fachbegriffe beim ersten Auftauchen in einem
Halbsatz erklären. Keine Befehle, keine Umgebungsvariablen, keine Dateipfade
außer im „Mehr Technik“-Verweis.

### Haupt-README zusätzlich

- Ein Satz, was das Projekt ist (Pflegezentren-Finder, Zweck).
- Was man mit der Anwendung tun kann (Suchen/Filtern, Datenpflege,
  BCC-E-Mail über das eigene Mailprogramm, Versandhistorie, Rollen).
- Das ganze Gebäude als Mermaid-Bild inkl. Datenimport; die zwei Server
  INT/PROD nur als Satz („Es gibt ein Testgebäude und das echte Gebäude“).
- Wegweiser: Tabelle „Ich will … → lies …“ mit den drei Unter-READMEs und
  den `docs/`-Dateien (ARCHITEKTUR, ENTWICKLUNG, BETRIEB, ROADMAP, …).
- „Lokal starten“ ist nur noch ein Link auf `docs/ENTWICKLUNG.md`.

### app/README.md (neu)

- Was die Fachabteilung tut, aus Sicht der Nutzerin: die Ansichten der
  Oberfläche (Übersicht, Einrichtungen, Datenpflege, E-Mail, Historie).
- Wer was darf (Lesend / Redaktion / Admins) als einfache Tabelle.
- Wie eine E-Mail entsteht (Auswahl → BCC-Pakete → eigenes Mailprogramm →
  Historie), als Mermaid-Ablauf; Vorteil: der Server verschickt selbst nichts.
- Woher die Daten kommen (wöchentlicher Import + manuell gepflegte Einträge,
  die der Import nicht überschreibt).
- Benutzerverwaltung (Menüpunkt „Benutzer“, nur für Admins): ist auf `main`
  vollständig vorhanden (#104, #106, #107), aber ab Werk ausgeschaltet. In der
  README als eigene Ansicht beschreiben, mit dem Hinweis „optional, wird vom
  Betrieb eingeschaltet“; Einschalten selbst steht in `docs/BETRIEB.md`.
  *(Entscheidung von Claude.)*

## Gewählter Ansatz und Alternativen

**A) Eine Technik-Datei pro Komponente (gewählt).**
Jede README verweist auf genau eine `docs/`-Datei. Inhalte ziehen weitgehend
unverändert um; wenig Risiko, klare Linie „eine Komponente, eine README,
eine Technik-Datei“, passt zum Gebäude-Bild. Nachteil: `docs/` wächst um fünf
Dateien.

**B) Nach Aufgabe sortiert** (alles Betriebliche in `BETRIEB.md`, dazu
`ENTWICKLUNG.md`, `SICHERHEIT.md`). Verworfen: `BETRIEB.md` würde auf ~1000
Zeilen wachsen, Inhalte müssten aufgeschnürt werden, die klare Zuordnung
Komponente → Datei ginge verloren.

Weitere verworfene Ideen: technische Teile in den Komponenten-Ordnern lassen
(widerspricht „Technik gehört nach `docs/`“); `docs/erklaerung.html` als
Übersicht wiederbeleben (rendert auf GitHub nicht, veraltet).

## Wohin was umzieht

| Heute | Neu |
|---|---|
| README §1 Architekturentscheidungen, §4 Hosting-Konzept (vollständig: Bild, Begründungen, Ports/Netz), §5 Sicherheitskonzept, §6 Bekannte Einschränkungen | `docs/ARCHITEKTUR.md`; INT/PROD-Details stehen schon in `BETRIEB.md` und werden dort nur verlinkt *(Entscheidung von Claude)* |
| README §2 Projektstruktur, §7 Lokal starten, Hinweise zu Tests | `docs/ENTWICKLUNG.md` |
| README §3 Datenquelle (technische Details) | `docs/APP.md` (Kurzfassung) mit Verweis auf `ImportSkript.md`/`GetDataFromAPI.md` |
| README §8 Server-Inbetriebnahme und Monitoring | `docs/BETRIEB.md` einarbeiten, Dubletten zusammenführen *(Entscheidung von Claude: BETRIEB.md beschreibt die Server-Einrichtung bereits)* |
| README §8 „Keycloak-Einstellungen: Realm-Datei, Skript, manuell“ + keycloak/README §9 „nur beim allerersten Start“ | zusammengeführt in `docs/KEYCLOAK.md`; BETRIEB.md verlinkt dorthin |
| Backups und Restore beider Datenbanken (README §8 „Datenbank-Backups“ + keycloak/README §11 komplett) | **ein** Abschnitt in `docs/BETRIEB.md`, weil er App- und Keycloak-DB gleichermaßen betrifft; `docs/KEYCLOAK.md` verlinkt dorthin *(Entscheidung von Claude)* |
| Technische Details der App (Module, API-Endpunkte, Login-Ablauf im Code, Fail-fast, Session-Cookie) | `docs/APP.md` (neu; Endpunkte grob, Verweis auf `/api/docs`) |
| keycloak/README §8, §10, §12–§14 (Betrieb, Admin-Konsole-Aufgaben, Theme, Healthcheck, Updates, Fehlersuche) + technischer Teil des Glossars | `docs/KEYCLOAK.md` |
| nginx/README §5–§9 (Dateien, Deploy, certbot, Änderungen, Fehlersuche) | `docs/NGINX.md` |

Fachlich erklärende Teile (Bildwörterbuch, Ablauf Login, Rollen/Gruppen,
Weg einer Anfrage, Wer-wohin) bleiben gekürzt in den READMEs. Ein kurzes
Glossar darf in den READMEs bleiben, wenn es nur fachliche Begriffe enthält.

## Verweise anpassen

Alle Stellen, die auf eine README oder einen README-Abschnitt verweisen,
zeigen danach auf die neue Zieldatei. Das gilt auch für Fehlermeldungen und
`echo`-Ausgaben (reine Textänderung, kein Verhaltenswechsel), z. B.
`app/main.py:41` („siehe README.md, Abschnitt 8“). Bekannt sind (Stand `main`,
Liste nicht abschließend):

- `.github/workflows/deploy-server.yml:134,181`, `.github/workflows/uptime.yml:58`,
  `.github/workflows/playwright.yml:1`
- `docker-compose.yml:101,116`, `.env.example:66`, `app/Dockerfile:19`
- `app/main.py:34,41`, `app/config.py:55,61`
- `scripts/generate_dev_cert.sh:4`, `e2e/docker-compose.e2e.yml:1`, `e2e/pytest.ini:19`
- `nginx/templates/sites/default.conf.template:30`,
  `nginx/templates/monitoring/monitoring.conf.template:34,71`
- `scripts/certbot-deploy-hook.sh:13,27`
- `docs/BETRIEB.md:189,207,210,274,300,357`, `docs/ImportSkript.md:119`
  (Anker `#11-backups-und-wiederherstellung` → neuer Backup-Abschnitt in `BETRIEB.md`), `docs/ROADMAP.md:7,57`
  (Anker `README.md#8-server-inbetriebnahme`)

Vor dem Abschluss nochmals per `grep` nach `README.md` suchen; jeder Anker
muss in der Zieldatei existieren.

## Einschränkungen

- Markdown + Mermaid, wie es GitHub rendert. Keine Bilddateien.
- Sprache Deutsch, „du“-Ansprache wie in den bestehenden READMEs.
- Nur Änderungen an `.md`-Dateien und an Verweis-Texten in Code/Konfiguration.
  Nach Änderungen in `app/` laufen `ruff` und `pytest` grün.
- Fakten in den READMEs müssen zum Stand auf `main` passen.

## Dem Builder überlassen

- Genaue Wortwahl, Emojis, Reihenfolge innerhalb des Rahmens.
- Form der Mermaid-Diagramme (flowchart/sequence) je Ablauf.
- Gliederung innerhalb der neuen `docs/`-Dateien.
- Ob `docs/BETRIEB.md` einen kurzen Hinweis-Block „Siehe auch KEYCLOAK.md /
  NGINX.md“ bekommt.
- Reihenfolge der Arbeit; sinnvoll ein Commit pro Komponente.
