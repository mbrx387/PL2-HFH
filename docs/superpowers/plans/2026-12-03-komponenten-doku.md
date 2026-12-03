# Komponenten-Doku Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Die READMEs von Repo, `app/`, `keycloak/` und `nginx/` werden zu kurzen, bildlichen Übersichten im gemeinsamen Gebäude-Bild; alle Technik zieht verlustfrei nach `docs/`.

**Architecture:** Erst die Technik-Dateien unter `docs/` befüllen (alte READMEs bleiben solange unverändert, damit nichts verloren geht), dann die READMEs neu schreiben, zuletzt alle Verweise im Repo umbiegen. Ein Link-/Anker-Prüfskript sichert jeden Schritt ab.

**Tech Stack:** Markdown + Mermaid (GitHub-Rendering), ruff, pytest.

**Spec:** `docs/superpowers/specs/2026-12-03-komponenten-doku-design.md`

## Global Constraints

- Sprache Deutsch, „du“-Ansprache.
- Markdown + Mermaid, keine Bilddateien.
- Gemeinsames Bild: 🛎️ Empfang = nginx · 🪪 Ausweisstelle = Keycloak · 🗂️ Fachabteilung = App · 🗄️ Archiv = Datenbank · 📦 Lieferant = wöchentlicher Datenimport. Begriffe in allen READMEs gleich.
- READMEs: Richtwert 80–150 Zeilen; keine Befehle, Umgebungsvariablen, Ports, Dateipfade – außer im einen „Mehr Technik“-Verweis am Ende.
- Rollen-Namen in den READMEs: Lesend / Redaktion / Admins (Keycloak-Gruppen).
- Technik-Inhalte werden verschoben, nicht inhaltlich überarbeitet; Dubletten zusammenführen ist erlaubt.
- Code/Konfiguration: nur Verweis-Texte (Kommentare, Fehlermeldungen, `echo`) ändern. Danach `ruff check .` und `pytest` grün.
- Fakten müssen zum Stand `main` passen (Benutzerverwaltung vorhanden, ab Werk aus).
- `docs/erklaerung.html` und `e2e/README.md` nicht anfassen.

## Review Focus

1. Ein Abschnitt der alten READMEs fehlt nach dem Umzug in jeder `docs/`-Datei (Betriebswissen verschwindet) → Abdeckungs-Check in Task 1 und 2 gegen `git show main:<datei>`.
2. Ein Anker (`datei.md#abschnitt`) zeigt nach dem Umbau ins Leere, weil sich Überschriften geändert haben → Link-Prüfskript in jedem Task.
3. Eine README rutscht zurück ins Technische (Befehl, Variable, Port) → Technik-grep in Task 3 und 4.
4. Die Bildwelt widerspricht sich zwischen READMEs (z. B. „Pförtner an der App“ in Keycloak vs. „Empfang“ in nginx) → Begriffs-grep in Task 4.
5. Ein Verweis in Code/Workflow nennt noch „README.md, Abschnitt 8/7“ → Restverweis-grep in Task 5.

---

### Task 0: Prüfskript bereitstellen (nicht committen)

**Files:**
- Create: `$CLAUDE_JOB_DIR/tmp/check_md_links.py` (außerhalb des Repos; falls `CLAUDE_JOB_DIR` fehlt: `/tmp/check_md_links.py`)

**Interfaces:**
- Produces: `python3 -I <pfad>/check_md_links.py` – prüft alle `*.md` im Repo (ohne `.venv`, `.git`, `node_modules`, `.superpowers`, `docs/superpowers`) auf relative Links, deren Datei fehlt oder deren `#anker` nicht existiert. Ausgabe je Fehler `datei:zeile -> ziel`, Exit-Code 1 bei Fehlern, sonst `OK` und Exit 0.

- [ ] **Step 1: Skript schreiben.** Anker-Bildung wie GitHub:

```python
def slug(heading: str) -> str:
    s = heading.strip().lower()
    s = re.sub(r"[^\w\- ]", "", s)   # Satzzeichen, Emojis, Backticks raus; Umlaute bleiben (\w)
    return s.replace(" ", "-")
```
Doppelte Überschriften bekommen `-1`, `-2` …. Überschriften in Codeblöcken (```` ``` ````) ignorieren. Externe Links (`http`, `mailto`) ignorieren.

- [ ] **Step 2: Gegen den Ist-Stand laufen lassen.**
Run: `python3 -I $CLAUDE_JOB_DIR/tmp/check_md_links.py`
Expected: Liste bekannter Fehler notieren (Basislinie); ab Task 1 dürfen keine neuen dazukommen, nach Task 5: `OK`.

---

### Task 1: Technik aus dem Haupt-README nach `docs/`

**Files:**
- Create: `docs/ARCHITEKTUR.md`, `docs/ENTWICKLUNG.md`, `docs/APP.md`
- Modify: `docs/BETRIEB.md`

**Interfaces:**
- Produces (Anker, auf die Task 3–5 verlinken):
  - `docs/ARCHITEKTUR.md`: `## Architekturentscheidungen`, `## Hosting-Konzept`, `## Sicherheitskonzept`, `## Bekannte Einschränkungen`
  - `docs/ENTWICKLUNG.md`: `## Projektstruktur`, `## Lokal starten`, `## Tests`
  - `docs/APP.md`: `## Aufbau`, `## Login und Berechtigungen`, `## API`, `## Datenquelle`, `## E-Mail-Übergabe`
  - `docs/BETRIEB.md`: neue Abschnitte `## Server-Inbetriebnahme` (Schritte 1–7 aus README §8), `## Monitoring`, `## Datenbank-Backups und Wiederherstellung` → Anker `#datenbank-backups-und-wiederherstellung`

- [ ] **Step 1: `docs/ARCHITEKTUR.md`** aus README §1, §4 (komplett inkl. ASCII-Bild und Begründungen), §5, §6. Kopfzeile: ein Satz Zweck + Link zurück auf `../README.md`. INT/PROD nur per Link auf `BETRIEB.md`.
- [ ] **Step 2: `docs/ENTWICKLUNG.md`** aus README §2 und §7, plus Abschnitt `## Tests` (pytest unter `tests/`, E2E: Link auf `../e2e/README.md`).
- [ ] **Step 3: `docs/APP.md`** aus README §3 und den App-spezifischen Teilen von §5 (OIDC/Login-Middleware, Rollen/Rechte, Fail-fast, Session-Cookie). `## API`: Router-Übersicht je ein Satz (`centers`, `mail`, `admin`, `auth`) + Verweis auf `/api/docs`. `## E-Mail-Übergabe`: Verweis auf `AP5_EMAIL_HISTORY.md`. Benutzerverwaltung: Satz + Link auf `BETRIEB.md#benutzerverwaltung-einschalten`.
- [ ] **Step 4: `docs/BETRIEB.md` ergänzen:** README §8 (ohne Unterabschnitt „Keycloak-Einstellungen: Realm-Datei, Skript, manuell“ – der geht in Task 2 nach KEYCLOAK.md) als `## Server-Inbetriebnahme` und `## Monitoring` vor `## Phase 4: Betrieb` einfügen; Dubletten mit Phase 3 zusammenführen statt doppelt halten. `## Datenbank-Backups und Wiederherstellung` = README §8 „Datenbank-Backups“ + `keycloak/README.md` §11 komplett (Einrichtung, Probe-Restore, Restore App-DB, Restore Keycloak-DB).
- [ ] **Step 5: Abdeckung prüfen.**
Run: `git show main:README.md | grep -n '^##'` – jede Überschrift §1–§8 und jede `###` darunter einer Zielstelle zuordnen (Liste im Commit-Body). Ebenso `keycloak/README.md` §11.
Expected: keine Überschrift ohne Ziel.
- [ ] **Step 6:** `python3 -I $CLAUDE_JOB_DIR/tmp/check_md_links.py` → keine neuen Fehler ggü. Basislinie.
- [ ] **Step 7: Commit** `docs: Technik aus README nach docs/ (ARCHITEKTUR, ENTWICKLUNG, APP, BETRIEB)`

---

### Task 2: Technik aus keycloak/ und nginx/ nach `docs/`

**Files:**
- Create: `docs/KEYCLOAK.md`, `docs/NGINX.md`

**Interfaces:**
- Consumes: `docs/BETRIEB.md#datenbank-backups-und-wiederherstellung` (Task 1)
- Produces: `docs/KEYCLOAK.md` mit `## Wie Keycloak bei uns läuft`, `## Die wichtigste Regel: nur beim allerersten Start`, `## Häufige Aufgaben in der Admin-Konsole`, `## Login-Theme und Gesundheitscheck`, `## Updates`, `## Wenn etwas schiefgeht`, `## Glossar`; `docs/NGINX.md` mit `## Die Dateien`, `## Deployment`, `## certbot`, `## Änderungen an der Konfiguration`, `## Wenn etwas schiefgeht`, `## Glossar`

- [ ] **Step 1: `docs/KEYCLOAK.md`** aus `keycloak/README.md` §8, §9, §10, §12, §13, §14, technische Glossar-Einträge; §9 mit README §8 „Keycloak-Einstellungen: Realm-Datei, Skript, manuell“ zusammenführen. Backups: nur ein Satz + Link `BETRIEB.md#datenbank-backups-und-wiederherstellung`. Bilder/Mermaid aus diesen Abschnitten mitnehmen.
- [ ] **Step 2: `docs/NGINX.md`** aus `nginx/README.md` §5–§9 und technische Glossar-Einträge, inkl. Monitoring-Subdomains und „Keine Override-Dateien“.
- [ ] **Step 3: Abdeckung prüfen** wie Task 1 Step 5 für `git show main:keycloak/README.md` und `main:nginx/README.md` (alle `##`/`###` mit technischem Inhalt haben ein Ziel).
- [ ] **Step 4:** Link-Prüfskript → keine neuen Fehler.
- [ ] **Step 5: Commit** `docs: Technik aus keycloak/ und nginx/ nach docs/`

---

### Task 3: keycloak/README.md und nginx/README.md neu

**Files:**
- Modify (komplett neu): `keycloak/README.md`, `nginx/README.md`

**Interfaces:**
- Consumes: `docs/KEYCLOAK.md`, `docs/NGINX.md` (Task 2)
- Produces: Titel „Keycloak – die Ausweisstelle unseres Gebäudes“, „nginx – der Empfang unseres Gebäudes“; Abschnittsstruktur nach Spec „Aufbau jeder README“ (Bild · Vergleich · Was macht sie? · Was bringt sie uns? · Zusammenspiel · Mehr Technik).

- [ ] **Step 1: nginx/README.md** – Bausteine aus dem Bestand: Vergleichstabelle (§1), „Der Weg einer Anfrage“ (§3) und „Wer wohin geschickt wird“ (§4) als Mermaid, ASCII-Bild §2 durch Mermaid im Gebäude-Bild ersetzen (Ports/Containernamen raus). Vorteile: eine Tür, Verschlüsselung, Schutz vor Überlastung, Chef-Etage gesperrt. certbot nur als „Dienstausweis wird automatisch erneuert“.
- [ ] **Step 2: keycloak/README.md** – Bausteine: Bild §1 (umgedeutet zur Ausweisstelle im Gebäude; Ausweis wird von der Fachabteilung geprüft, Weg führt über den Empfang), Bildwörterbuch §2, Aufbau §3, Ausweise §4, Login Schritt für Schritt §5, Rollen und Gruppen §6, Schutzmechanismen §7 – jeweils gekürzt, ohne Variablen/Befehle. Fachliches Glossar am Ende erlaubt.
- [ ] **Step 3: Technik-Check.**
Run: `grep -nE '^\s*```(bash|sh|shell)|[A-Z][A-Z_]{5,}=|docker |\.sh\b|:[0-9]{4}\b|/opt/' keycloak/README.md nginx/README.md`
Expected: keine Treffer.
- [ ] **Step 4: Länge.** `wc -l keycloak/README.md nginx/README.md` → je 80–150 (Abweichung bis ~170 mit Begründung ok).
- [ ] **Step 5:** Link-Prüfskript → keine neuen Fehler.
- [ ] **Step 6: Commit** `docs(readme): keycloak und nginx als bildliche Übersicht`

---

### Task 4: app/README.md neu, README.md neu

**Files:**
- Create: `app/README.md`
- Modify (komplett neu): `README.md`

**Interfaces:**
- Consumes: alle `docs/`-Dateien aus Task 1–2, `keycloak/README.md`, `nginx/README.md` (Task 3)
- Produces: `README.md` mit Gebäude-Mermaid, Abschnitt „Was man damit tun kann“, Wegweiser-Tabelle „Ich will … → lies …“

- [ ] **Step 1: app/README.md** – Titel „App – die Fachabteilung“. Inhalte laut Spec: Ansichten (Übersicht, Einrichtungen, Datenpflege, E-Mail, Historie, Benutzer [optional, vom Betrieb eingeschaltet, nur Admins]); Tabelle wer was darf (Lesend: lesen, E-Mail, Historie · Redaktion: + Einrichtungen anlegen/ändern/deaktivieren · Admins: + Benutzer, falls eingeschaltet); Mermaid „Wie eine E-Mail entsteht“ (Auswahl → Pakete à max. 20 Adressen → eigenes Mailprogramm → Historie → „Versendet“ von Hand bestätigen); „Woher die Daten kommen“ (Lieferant wöchentlich, manuell gepflegte Einträge bleiben erhalten). Mehr Technik → `../docs/APP.md`. Fakten vorher gegen `app/routers/*.py`, `app/templates/index.html` prüfen.
- [ ] **Step 2: README.md** – Ein Satz Projekt; „Was man damit tun kann“; Gebäude als Mermaid (Internet → Empfang → Fachabteilung/Ausweisstelle → Archiv, Lieferant → Archiv); ein Satz Testgebäude (INT) / echtes Gebäude (PROD); „Die Räume im Einzelnen“ mit Links auf die drei Unter-READMEs; Wegweiser-Tabelle mit ARCHITEKTUR, ENTWICKLUNG („Lokal starten“), BETRIEB, APP, KEYCLOAK, NGINX, DATENBANKSCHEMA, ImportSkript, ROADMAP.
- [ ] **Step 3: Technik-Check** wie Task 3 Step 3 für `README.md app/README.md` → keine Treffer.
- [ ] **Step 4: Bildwelt-Check.**
Run: `grep -nE 'Pförtner|Ausweisbehörde|Bürogebäude' README.md app/README.md keycloak/README.md nginx/README.md`
Expected: keine Treffer (bzw. nur bewusst und konsistent mit dem Gebäude-Bild).
- [ ] **Step 5: Länge.** `wc -l README.md app/README.md` → 80–150 (README bis ~170 ok).
- [ ] **Step 6:** Link-Prüfskript → keine neuen Fehler.
- [ ] **Step 7: Commit** `docs(readme): Haupt-README und app/README als Gebäude-Übersicht`

---

### Task 5: Verweise im ganzen Repo umbiegen

**Files (Modify, nur Verweis-Text):**
- `app/main.py:34,41` → `docs/BETRIEB.md` (Server-Inbetriebnahme)
- `app/config.py:55,61` → `docs/ARCHITEKTUR.md` bzw. `docs/BETRIEB.md`
- `app/Dockerfile:19` → `docs/ARCHITEKTUR.md`
- `.env.example:66`, `docker-compose.yml:116`, `.github/workflows/deploy-server.yml:134` → `docs/BETRIEB.md`
- `docker-compose.yml:101`, `.github/workflows/deploy-server.yml:181`, `.github/workflows/uptime.yml:58`, `nginx/templates/sites/default.conf.template:30`, `nginx/templates/monitoring/monitoring.conf.template:34,71`, `scripts/certbot-deploy-hook.sh:13,27`, `scripts/generate_dev_cert.sh:4` → `docs/NGINX.md`
- `e2e/docker-compose.e2e.yml:1`, `e2e/pytest.ini:19`, `.github/workflows/playwright.yml:1` → `docs/ENTWICKLUNG.md`
- `docs/BETRIEB.md` (alle README-Verweise), `docs/ImportSkript.md:119` → `BETRIEB.md#datenbank-backups-und-wiederherstellung`, `docs/ROADMAP.md:7,57`

- [ ] **Step 1: Restverweise suchen.**
Run: `grep -rnE 'README(\.md)?' --exclude-dir={.git,.venv,.superpowers,superpowers,node_modules,.pytest_cache} . | grep -vE '^\./(e2e/README\.md|docs/erklaerung\.html)'`
Jeden Treffer prüfen: zeigt er auf Technik, die jetzt in `docs/` liegt, → umbiegen. Verweise, die bewusst auf eine Übersichts-README zeigen, bleiben.
- [ ] **Step 2: Verweise ändern** (Liste oben; zeilengenau nur den Verweis-Text).
- [ ] **Step 3: Erneut Step-1-Befehl.**
Expected: kein Treffer mehr mit „Abschnitt 7/8“ oder „Abschnitt 11“; jeder verbleibende README-Verweis ist bewusst.
- [ ] **Step 4: Code-Checks.**
Run: `ruff check . && pytest -q`
Expected: beides grün.
- [ ] **Step 5:** Link-Prüfskript → `OK` (bzw. nur Basislinien-Fehler aus Dateien, die laut Spec nicht angefasst werden).
- [ ] **Step 6: Commit** `docs: Verweise auf neue docs/-Dateien umgestellt`
