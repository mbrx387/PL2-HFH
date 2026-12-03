# Betrieb: INT und PROD

Es gibt zwei Server mit genau demselben Aufbau (Docker Compose, nginx,
Keycloak, certbot):

| | **INT** | **PROD** |
|---|---|---|
| Server | bisheriger self-hosted Linux-Server | Server der HFH |
| Adresse | `https://projekthfh.tech` | `https://v2202610444932546348.hotsrv.de` |
| Bekommt | jeden PR **und** jeden Merge nach `main` | nur Merges nach `main` |
| Daten | bisheriger Datenbestand, bleibt unverändert | echte Daten und Nutzer |
| GitHub-Environment | `INT` | `PROD` (nur Branch `main`) |

```
PR öffnen / pushen
   └─ test ─► Image sha-<PR-Commit> ─► deploy-int  (INT zeigt den PR)
                                          │
              Merge-Button nur bei grünem deploy-int (Ruleset auf main)
                                          ▼
Merge nach main
   └─ test ─► Image sha-<main-Commit> ─► deploy-int ─► deploy-prod
                                          (INT = main)  (PROD = main)
```

Der Merge ist die Freigabe. Eine zusätzliche Klick-Freigabe gibt es nicht.
`deploy-prod` läuft nur, wenn `deploy-int` mit **demselben** Commit grün war.

---

## Namen

Alles Bestehende behält seinen Namen und gilt für INT. Neues für PROD endet auf
`_PROD`. GitHub erlaubt in Secret- und Variablennamen keinen Bindestrich. Linux
lehnt Großbuchstaben in Benutzernamen ab, deshalb dort `-prod`.

| INT (unverändert) | PROD (neu) | Wo |
|---|---|---|
| Secret `SSH_HOST` | Secret `SSH_HOST_PROD` | GitHub → Environment `PROD` |
| Secret `SSH_USER` | Secret `SSH_USER_PROD` | GitHub → Environment `PROD` |
| Secret `SSH_PRIVATE_KEY` | Secret `SSH_PRIVATE_KEY_PROD` | GitHub → Environment `PROD` |
| – (Port 22) | Secret `SSH_PORT_PROD` (HFH: `2223`) | GitHub → Environment `PROD` |
| Variable `PUBLIC_HOST` | Variable `PUBLIC_HOST_PROD` | GitHub → Repository-Variablen |
| Deploy-User `<SSH_USER>` | Deploy-User `<SSH_USER>-prod` | HFH-Server |
| Secret `ZQP_API_URL` | – (ETL läuft in GitHub) | GitHub |
| `/opt/pl2-hfh`, `.env`-Schlüssel | gleich, eigene Werte | Server |

**PROD wird über `PUBLIC_HOST_PROD` eingeschaltet.** Solange diese Variable
fehlt, überspringen `deploy-prod`, der PROD-Teil von `uptime.yml` und der
PROD-Ablage der CSV in `GetDataFromAPI.yml` ihre Arbeit. Erst setzen, wenn Phase 1 bis 3
erledigt sind.

---

## Phase 1: HFH-Server prüfen (nur lesen)

**Was die HFH vorgegeben hat (2026-11-30)**

| | Wert |
|---|---|
| Hostname | `v2202610444932546348.hotsrv.de` → `62.83.74.19` (öffentlich, gemeinsame IPv4, kein eigener DNS-Eintrag nötig) |
| SSH | Port `2223` auf der gemeinsamen IPv4 (→ `SSH_PORT_PROD`) |
| Port 80 | für diesen Hostnamen an den Container `10.241.155.111:80` weitergeleitet |
| Port 443 | TLS-Passthrough an `10.241.155.111:443` – unser nginx hält das Zertifikat, certbot läuft im Container |
| Subdomains | keine – Monitoring (Uptime Kuma, Netdata) läuft nur auf INT, PROD prüft `uptime.yml` |
| Client-IP | wegen des Passthrough sieht nginx die IP des HFH-Proxys, nicht die der Besucher (nur Logs betroffen) |

**Zuerst – ohne das geht nichts weiter:** Docker muss im Container laufen.
```bash
docker run --rm hello-world
docker volume create probe && docker run --rm -v probe:/d alpine touch /d/x && docker volume rm probe
```
Scheitert das (Nesting oder Storage-Treiber fehlt), hier stoppen und die
HFH-IT um Docker-Nesting oder eine VM bitten.

Erst wenn alle Punkte erfüllt sind, geht es mit Phase 2 weiter.

**Mit der HFH-IT klären**
- [ ] Wer hat root, wer ist Ansprechperson? Gibt es Wartungsfenster und Patch-Vorgaben?
- [ ] Sichert die HFH den Server, oder sichern wir selbst?
- [ ] Datenschutz: In Keycloak liegen personenbezogene Daten (Namen, E-Mail).
      Verfahrensverzeichnis und Zuständigkeit klären.
- [ ] Ist Let's Encrypt erlaubt, oder sind HFH-Zertifikate Pflicht (z. B. DFN/HARICA)?
- [ ] Schließt das Container-Backup der HFH `/var/backups/pl2-hfh` ein, und wie wird ein Restore angefragt?

**System**
```bash
cat /etc/os-release; uname -m             # Debian/Ubuntu, x86_64 (Image gibt es nur für amd64)
nproc; free -h; df -h /opt /var/lib/docker # Richtwert: ≥ 2 vCPU, ≥ 4 GB RAM, ≥ 20 GB frei
timedatectl                                # "NTP service: active" (wichtig für TLS und Login-Token)
sudo ss -tlnp                              # 80 und 443 dürfen nicht belegt sein
docker --version 2>/dev/null; systemctl list-units --type=service --state=running
env | grep -i proxy                        # Muss ein Proxy benutzt werden?
```

**Netz von außen** (vom Laptop)
```bash
nc -vz v2202610444932546348.hotsrv.de 2223; nc -vz v2202610444932546348.hotsrv.de 80; nc -vz v2202610444932546348.hotsrv.de 443
```
- [ ] SSH ist auch **aus GitHub Actions** erreichbar. Die Runner-IP-Bereiche
      sind groß und wechseln, eine Allowlist reicht dafür nicht. Test: einmal
      einen Workflow mit `ssh-keyscan -p 2223 v2202610444932546348.hotsrv.de` laufen lassen.

**Netz nach außen** (vom Server)
```bash
curl -sI https://ghcr.io | head -1
curl -sI https://github.com | head -1
curl -s  https://acme-v02.api.letsencrypt.org/directory | head -3
curl -sI https://download.docker.com | head -1
```

**DNS und SSH**
```bash
dig +short v2202610444932546348.hotsrv.de; dig CAA hotsrv.de   # 2026-11-30: 62.83.74.19, kein CAA
sudo sshd -T | grep -Ei 'passwordauthentication|permitrootlogin|^port|allowusers|allowgroups'
```

## Phase 2: Grundvoraussetzungen (einmalig, als root)

```bash
# 1) System
apt update && apt full-upgrade -y
apt install -y unattended-upgrades git curl python3 ca-certificates
timedatectl set-timezone Europe/Berlin

# 2) Docker Engine + Compose-Plugin aus dem offiziellen Docker-Repo
#    (Anleitung: https://docs.docker.com/engine/install/). Dieselbe
#    Major-Version wie auf INT (dort: docker version).
systemctl enable --now docker
docker run --rm hello-world

# 3) Deployment-User-PROD (die docker-Gruppe ist root-gleich: nur dieser User)
useradd -m -s /bin/bash <SSH_USER>-prod
usermod -aG docker <SSH_USER>-prod
install -d -m 700 -o <SSH_USER>-prod -g <SSH_USER>-prod /home/<SSH_USER>-prod/.ssh
install -d -o <SSH_USER>-prod -g <SSH_USER>-prod /opt/pl2-hfh

# 4) certbot (dieselbe Variante wie auf INT: apt)
apt install -y certbot
```

**SSH-Schlüssel nur für PROD.** Er wird auf dem eigenen Rechner erzeugt, nicht
der INT-Schlüssel:
```bash
ssh-keygen -t ed25519 -C "github-actions-prod" -f ./deploy_prod -N ""
```
- `deploy_prod.pub` kommt auf dem Server nach
  `/home/<SSH_USER>-prod/.ssh/authorized_keys` (Rechte `600`, Besitzer der User).
- Den Inhalt von `deploy_prod` trägst du selbst in GitHub als
  `SSH_PRIVATE_KEY_PROD` ein. Danach die lokale Datei löschen.

**Härten**
- [ ] `/etc/ssh/sshd_config`: `PasswordAuthentication no`, `PermitRootLogin no`.
      Admins mit persönlichem Account und Schlüssel.
- [ ] Firewall (ufw oder HFH-Vorgabe): eingehend nur 22, 80, 443.
      Keycloak-Admin (8080) ist ohnehin nur an `127.0.0.1` gebunden.

## Phase 3: Applikation

### 3.1 GitHub (Settings)
- [ ] **Environments:** `INT` ohne Regeln. Bei `PROD` unter „Deployment
      branches“ nur `main` zulassen.
- [ ] **Environment `PROD` → Secrets:** `SSH_HOST_PROD`, `SSH_USER_PROD`,
      `SSH_PRIVATE_KEY_PROD`, `SSH_PORT_PROD`. Der HFH-Container hat keine eigene
      öffentliche IPv4: SSH läuft über die gemeinsame IPv4 mit eigenem Port. GitHub-Runner
      können kein IPv6, die IPv6-Adresse des Containers hilft hier also nicht.
- [ ] **Bestehendes nicht anfassen:** `SSH_HOST`, `SSH_USER`, `SSH_PRIVATE_KEY`,
      `PUBLIC_HOST`, `ZQP_API_URL`.
- [ ] **Ruleset für `main`:** PR erforderlich. Required status checks
      `test` und `deploy-int / deploy`. „Require branches to be up to date before
      merging“ aktivieren, damit der auf INT getestete Stand genau der ist, der
      nach `main` kommt.
- [ ] **Dependabot:** Dependabot-PRs bekommen keine normalen Secrets, und
      `deploy-int` würde scheitern. Deshalb `SSH_HOST`, `SSH_USER` und
      `SSH_PRIVATE_KEY` zusätzlich unter *Settings → Secrets → Dependabot* anlegen.
- [ ] **Variable `PUBLIC_HOST_PROD`** erst ganz am Ende setzen (Abschnitt 3.4).

### 3.2 PROD-`.env`
`/opt/pl2-hfh/.env` aus `.env.example` anlegen (Besitzer `<SSH_USER>-prod`,
Rechte `600`). Alle Secrets **neu** erzeugen (`openssl rand -base64 32`), keine
Werte von INT übernehmen. Die Werte trägst nur du ein.

| Schlüssel | PROD-Wert |
|---|---|
| `APP_PUBLIC_URL` | `https://v2202610444932546348.hotsrv.de`, daraus entsteht `PUBLIC_HOST` automatisch |
| `ALLOWED_ORIGINS` | `https://v2202610444932546348.hotsrv.de` |
| `KC_HOSTNAME` | `https://v2202610444932546348.hotsrv.de/idp` |
| `OIDC_ISSUER` | `https://v2202610444932546348.hotsrv.de/idp/realms/hfh-pflege` |
| `SECRET_KEY`, `APP_DB_PASSWORD`, `KEYCLOAK_DB_PASSWORD`, `KEYCLOAK_ADMIN_PASSWORD` | neu |
| `OIDC_CLIENT_SECRET` | nach dem Realm-Import aus Keycloak (README, Abschnitt 8) |
| `KEYCLOAK_ADMIN_CLIENT_SECRET` | Secret des Clients `pflege-finder-admin` (Benutzerverwaltung; fehlt es, warnt der Deploy) |
| `MONITORING_SUBDOMAINS` | nicht setzen (nur INT: `true`) |

### 3.3 Zertifikat, Keycloak, Daten
1. **Repo und Übergangszertifikat** (als `<SSH_USER>-prod`):
   ```bash
   cd /opt/pl2-hfh
   git init -b main && git remote add origin https://github.com/mbrx387/PL2-HFH.git
   git fetch origin main && git checkout -f main
   ./scripts/generate_dev_cert.sh
   # Vor dem ersten Deploy, damit nginx schon auf den PROD-Namen hoert
   # (sonst beantwortet es die certbot-Pruefung nicht). Der Deploy
   # schreibt die Zeile spaeter selbst neu. .env muss dazu schon existieren (3.2).
   echo 'PUBLIC_HOST=v2202610444932546348.hotsrv.de' >> .env
   # Leere Datei, sonst legt Docker an ihrer Stelle einen Ordner an.
   touch nginx/htpasswd.monitoring && chmod 644 nginx/htpasswd.monitoring
   ```
2. **certbot** wie in [`nginx/README.md`](../nginx/README.md), Abschnitt 7
   („Einrichtung auf einem neuen Server“), mit `--cert-name v2202610444932546348.hotsrv.de`.
   Danach `certbot renew --dry-run`.
3. **Keycloak:** Inbetriebnahme wie im README, Abschnitt 8. Redirect-URIs und
   Web-Origins des Clients `pflege-finder` auf `https://v2202610444932546348.hotsrv.de`.
   Master-Realm mit persönlichen Admins und OTP.
4. **Datenumzug (einmalig, nur `pflegedb`):** Die Anwendungsdaten kommen
   von INT. Keycloak wird **nicht** kopiert – ein Dump trüge die
   Client-Secrets, Realm-Schlüssel und Admin-Zugänge von INT nach PROD.
   Nutzer bekommen auf PROD neue Konten (Punkt 3).
   ```bash
   # INT
   docker compose exec -T app-db pg_dump -U pl2 -Fc pflegedb > app.dump
   # per scp auf PROD kopieren, dann auf PROD:
   docker compose up -d app-db
   docker compose exec -T app-db pg_restore -U pl2 -d pflegedb --clean --if-exists < app.dump
   ```
   Danach die Dumps auf beiden Servern löschen. INT bleibt, wie es ist.
5. **Cron-Jobs** (als root, im Projektordner):
   ```bash
   ./scripts/setup_import_cron.sh      # CSV-Import sonntags 02:00 UTC
   mkdir -p /var/log/pl2-hfh
   printf '%s\n' '30 3 * * * root /opt/pl2-hfh/scripts/backup_db.sh >> /var/log/pl2-hfh/backup.log 2>&1' \
     > /etc/cron.d/pl2-hfh-backup      # tägliches Datenbank-Backup
   ```
   `scripts/backup_db.sh` schreibt nach `/var/backups/pl2-hfh` (14 Tage).
   Die Kopie außerhalb des Servers übernimmt das Container-Backup der HFH.
6. **Monitoring:** `MONITORING_SUBDOMAINS` in der PROD-`.env` **nicht**
   setzen. Uptime Kuma und Netdata laufen nur auf INT (dort
   `MONITORING_SUBDOMAINS=true`). PROD prüft `uptime.yml` täglich von außen;
   optional einen Kuma-Monitor auf INT für `https://v2202610444932546348.hotsrv.de/healthz` anlegen.

### 3.4 Einschalten
1. Variable **`PUBLIC_HOST_PROD`** = `v2202610444932546348.hotsrv.de` setzen.
2. Actions → „Build & Deploy“ → *Run workflow* mit dem aktuellen `main`-Commit
   (voller SHA). Das ist der erste PROD-Deploy.
3. Von außen prüfen:
   ```bash
   curl -fsS https://v2202610444932546348.hotsrv.de/healthz
   curl -sI https://v2202610444932546348.hotsrv.de/ | grep -i -E 'strict-transport|location'
   curl -s -o /dev/null -w '%{http_code}\n' https://v2202610444932546348.hotsrv.de/idp/admin/   # 404
   ```
   Login im Browser und die Rollen (Lesen / Redaktion / Admin) testen.
4. Erst danach die PROD-Adresse an die Nutzer geben.

---

## Benutzerverwaltung einschalten

Die Benutzerverwaltung (Menüpunkt „Benutzer“, nur für Admins) ist ab Werk aus.
Sie nutzt den Keycloak-Service-Account `pflege-finder-admin`. Einschalten, erst
auf INT, dann auf PROD (Server `/opt/pl2-hfh`, User `deploy`):

1. Client anlegen bzw. aktualisieren: `./keycloak/configure.sh` (fragt das
   Admin-Passwort ab). Ein bestehender Realm kennt den Client
   `pflege-finder-admin` sonst nicht – `realm-export.json` wird nur beim
   allerersten Start importiert. Das Skript setzt Rollen, Scope-Mappings und
   den Client-Scope `kc-admin-api`; ohne diesen lehnt Keycloak ab 26.8.2 jede
   Admin-Anfrage mit 401 ab (App zeigt „Service-Account-Berechtigungen fehlen“).
   Danach das Secret auslesen und in der `.env` eintragen
   (`KEYCLOAK_ADMIN_CLIENT_SECRET=<Secret>`):
   ```bash
   CID=$(docker compose exec -T keycloak /opt/keycloak/bin/kcadm.sh get clients -r hfh-pflege -q clientId=pflege-finder-admin --fields id --format csv --noquotes)
   docker compose exec -T keycloak /opt/keycloak/bin/kcadm.sh get clients/$CID/client-secret -r hfh-pflege
   ```
2. Rechte des Service-Accounts prüfen. Zuerst im Container anmelden (ohne `-T`,
   damit die Passwortabfrage klappt; nötig nach jedem Neustart, sonst meldet
   `kcadm.sh` „No server specified“, siehe `keycloak/README.md`):
   ```bash
   cd /opt/pl2-hfh
   docker compose exec keycloak /opt/keycloak/bin/kcadm.sh config credentials --server http://localhost:8080/idp --realm master --user admin
   ```
   Meldet `kcadm.sh` danach „Invalid token issuer“ (im Realm `master` ist eine
   `frontendUrl` gesetzt), denselben Anmeldebefehl noch einmal ausführen.
   Dann die Rechte abfragen:
   ```bash
   docker compose exec -T keycloak /opt/keycloak/bin/kcadm.sh get-roles -r hfh-pflege --uusername service-account-pflege-finder-admin --cclientid realm-management
   ```
   Erwartet: `view-users`, `manage-users`, `query-groups`. Fehlt eine Rolle,
   sie dem Service-Account im Client `realm-management` zuweisen.
3. In der `.env` `KEYCLOAK_ADMIN_ENABLED=true` setzen.
4. App neu starten: `docker compose up -d app`.
   Auf PROD wird `KEYCLOAK_ADMIN_ENABLED` erst eingeschaltet, nachdem die neue
   Oberfläche (Etappe 3) gemergt ist.
5. Als Admin anmelden: Menüpunkt „Benutzer“ ist sichtbar, die Liste lädt.
   Ist die Keycloak-Verwaltung nicht erreichbar oder fehlen Rechte, bleibt der
   Bereich aus bzw. zeigt eine Fehlermeldung (503).

**Erwartet beim ersten Deploy dieser Funktion:** Alle bestehenden
Login-Sitzungen werden einmal beendet (Sitzungen ohne `login_at` müssen sich neu
anmelden). Das ist gewollt, kein Fehler.

**Änderungen direkt in der Keycloak-Konsole:** Deaktivieren oder Gruppenwechsel
dort wirken nicht auf laufende App-Sitzungen, denn die frühere Sitzungsprüfung
wurde bewusst entfernt. Solche Änderungen deshalb in der App vornehmen (sie
widerruft den Zugriff und beendet die Keycloak-Sitzung) oder die Person muss
sich neu anmelden.

**Ausschalten:** `KEYCLOAK_ADMIN_ENABLED=false`, dann `docker compose up -d app`.

Ablauf für eine Vorführung: `docs/DEMO_BENUTZERVERWALTUNG.md`.

---

## Phase 4: Betrieb

**Jede Änderung:** PR → INT prüfen (`projekthfh.tech`) → Merge → INT und PROD
laufen automatisch.

**INT ist geteilt.** INT zeigt immer den zuletzt deployten PR. Hat danach ein
anderer PR deployt, vor dem Merge den eigenen PR erneut deployen: *Re-run* des
Jobs `deploy-int`. Läuft ein INT-Deploy gerade, wartet der nächste. Von mehreren
wartenden bleibt nur der neueste, ältere werden abgebrochen und brauchen ein Re-run.
Trifft das den Deploy eines Merges, wird PROD nicht aktualisiert – der Job
`prod-not-deployed` färbt den Lauf dann rot und nennt den SHA zum Nachholen.

**INT-Server einrichten oder neu aufsetzen:** in der INT-`.env`
`MONITORING_SUBDOMAINS=true` setzen. Ohne diese Zeile sind `kuma.` und
`netdata.projekthfh.tech` aus (der Deploy warnt, wenn Kuma/Netdata trotzdem laufen).

**Rollback PROD**
- Actions → „Build & Deploy“ → *Run workflow* → SHA eines älteren Commits von
  `main`. Das Image `sha-<voller SHA>` existiert bereits. Commits von vor der
  Umstellung auf volle SHAs (2026-11) haben nur `sha-<7 Zeichen>`: dafür den
  Notfallweg unten nehmen.
- Notfall ohne GitHub: auf dem Server in der `.env` `IMAGE_TAG=sha-<alt>`
  setzen und `docker compose --profile sso up -d` ausführen. Die Konfiguration
  aus dem Repo bleibt dabei auf dem neuen Stand.

**Überwachung**
- `uptime.yml` prüft täglich beide Hosts: `/healthz` und Zertifikat mit weniger
  als 21 Tagen Restlaufzeit. Schlägt das fehl, kommt eine GitHub-Mail an die
  Repo-Beobachter.

**Regelmäßig**

| Wann | Was |
|---|---|
| automatisch | Sicherheitsupdates (`unattended-upgrades`), certbot-Timer |
| monatlich | `apt full-upgrade` und Neustart im Wartungsfenster, erst INT, dann PROD. Dependabot-PRs mergen (laufen über INT) |
| quartalsweise | Ein Backup von PROD auf einem Wegwerf-Rechner (lokales Docker, nicht INT) zurückspielen und testen. Liste prüfen, wer SSH auf PROD und Admin in Keycloak hat |
| jährlich und beim Ausscheiden eines Teammitglieds | `SSH_PRIVATE_KEY_PROD` rotieren (neues Paar, `authorized_keys` und Secret tauschen) |

**Störungen**

| Symptom | Erste Schritte |
|---|---|
| `deploy-int` rot, Merge gesperrt | Job-Log lesen. Meist `.env`-Prüfung, `nginx -t` oder Health-Check. Fix per neuem Commit im PR |
| `deploy-prod` rot nach Merge | PROD läuft mit dem alten Stand weiter, wenn `nginx -t` scheitert. Sonst `docker compose ps` und `logs` auf PROD, Rollback (oben) |
| 502 | `docker compose ps`: Ist die App `healthy`? `docker compose logs app --tail=100` |
| Zertifikatswarnung | `certbot certificates`, `nginx/README.md` Abschnitt 9 |
| Login geht nicht | `docker compose logs keycloak --tail=100`. `KC_HOSTNAME` und Redirect-URIs zur Domain passend? |
| „Secret SSH_HOST_PROD fehlt“ | Secret im Environment `PROD` anlegen, nicht unter den Repository-Secrets |

Logs: `docker compose logs <dienst>`. Pro Dienst höchstens 5 × 10 MB.
