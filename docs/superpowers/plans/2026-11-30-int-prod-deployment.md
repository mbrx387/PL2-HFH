# INT + PROD Deployment (HFH server) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Keep the own server (`projekthfh.tech`) as INT and deploy every merge to `main` additionally to the HFH server (`https://v2202610444932546348.hotsrv.de`) as PROD.

**Architecture:** GitHub-hosted runners deploy over SSH to both servers using the reusable `deploy-server.yml` that already exists on this branch; PROD runs only after INT was green with the same commit and is switched on by the repo variable `PUBLIC_HOST_PROD`. Part A (code) is done by an agent on branch `feat/int-prod-deployment`; Parts B (GitHub settings) and C (HFH server) are manual checklists for the user — they are *not* agent tasks.

**Tech Stack:** GitHub Actions (`appleboy/ssh-action@v1`, `appleboy/scp-action@v1`), Docker Compose, nginx 1.31-alpine (envsubst templates), certbot, Keycloak 26, PostgreSQL, Python 3.12 (ruff, pytest).

**Spec:** `docs/superpowers/specs/2026-11-30-int-prod-deployment-design.md`

## Global Constraints

- PROD hostname: `v2202610444932546348.hotsrv.de` (→ `62.83.74.19`); SSH port `2223`; container IP `10.241.155.111`; port 80 forwarded, port 443 TLS passthrough.
- No subdomains on PROD: the rendered PROD nginx config must not contain `kuma.` or `netdata.`.
- INT must render the same hosts as today: `projekthfh.tech`, `www.projekthfh.tech`, `kuma.projekthfh.tech`, `netdata.projekthfh.tech` (the latter two with basic auth from `nginx/htpasswd.monitoring`).
- Secrets/variables: INT unchanged (`SSH_HOST`, `SSH_USER`, `SSH_PRIVATE_KEY`, optional `SSH_PORT`, `PUBLIC_HOST`, `ZQP_API_URL`); PROD = same names with suffix `_PROD`, stored in GitHub Environment `PROD`. PROD is "on" only when `vars.PUBLIC_HOST_PROD != ''`.
- Never reuse INT secrets on PROD; never version a `.env` (only `.env.example`).
- Monitoring (Uptime Kuma, Netdata) is INT-only. Keycloak on PROD starts fresh. Only `pflegedb` is copied from INT to PROD, once. INT data and users are left as they are.
- Repo docs and workflow comments are written in German, without umlauts in workflow/shell comments (match existing files).
- Do not change application code under `app/`.

## Review Focus

1. **INT `.env` without `MONITORING_SUBDOMAINS` after merge** — INT would silently lose kuma/netdata. Mitigation: user sets `MONITORING_SUBDOMAINS=true` on INT before merging (B0); Task 6 Step 3 verifies the subdomains still answer on INT.
2. **PROD without `nginx/htpasswd.monitoring`** — Docker would create a directory at that path. Expected: deploy creates an empty file (mode 644) before `compose up` if missing (Task 3 Step 2).
3. **INT `.env` without `KEYCLOAK_ADMIN_CLIENT_SECRET`** — expected: deploy emits a `::warning::`, not an error, so INT deploys don't break (Task 3 Step 1).
4. **ETL run while PROD is not yet switched on** — expected: PROD staging is skipped with a notice, INT staging runs as before (Task 4 Step 2).
5. **Re-render on deploy** — the re-render before `nginx -s reload` must apply the same monitoring toggle as container start, otherwise PROD gets the subdomain vhosts back on every deploy (Task 3 Step 3; Task 2's check script runs the toggle the same way).

---

## Part A — Source code (agent tasks, branch `feat/int-prod-deployment`)

### Task 1: Bring the branch up to date with `origin/main`

**Files:** conflicts expected in `.github/workflows/deploy.yml`, `.github/workflows/GetDataFromAPI.yml`, `docker-compose.yml`, `nginx/conf.d/default.conf` (deleted on branch, modified on main), `nginx/README.md`, `README.md`, `keycloak/README.md`, `.env.example`, `docs/ROADMAP.md`, `.github/dependabot.yml`.

**Interfaces:**
- Produces: a branch containing every commit of `origin/main` plus this branch's deploy work; `nginx/conf.d/default.conf` no longer exists, its main-side additions live in `nginx/templates/sites/default.conf.template` (kuma/netdata parts using `${PUBLIC_HOST}`; Task 2 makes them switchable).

- [ ] **Step 1:** `git fetch origin && git merge origin/main` (merge, not rebase: the branch is pushed; one merge commit keeps the conflict resolution reviewable).
- [ ] **Step 2:** Resolve conflicts with these rules:
  - Workflows: keep the branch's structure (env-guard, `deploy-int`/`deploy-prod` via `deploy-server.yml`; matrix `load` job in `GetDataFromAPI.yml`). For `GetDataFromAPI.yml` take main's `import` job as-is and keep the branch's `load` job untouched for now — Task 4 reshapes it.
  - `nginx/conf.d/default.conf`: keep it deleted; port main's changes (port-80 `server_name` additions, `/kuma`, `/netdata` redirects, server blocks 5 and 6) into the template, replacing `projekthfh.tech` with `${PUBLIC_HOST}` (`kuma.${PUBLIC_HOST}`, `netdata.${PUBLIC_HOST}`).
  - `docker-compose.yml`: keep both the branch's nginx `environment`/`templates` mount and main's `htpasswd.monitoring` mount, `uptime-kuma`, `netdata`, volumes.
  - Docs/`.env.example`: keep both sides' content.
- [ ] **Step 3: Verify**
  Run: `ruff check . && pytest -q && docker compose --profile sso --profile monitoring config --quiet && git grep -n "conf.d/default.conf" -- ':!docs/superpowers'`
  Expected: ruff/pytest pass; compose config silent; grep only hits explanatory text (no live mount of `conf.d/default.conf`).
- [ ] **Step 4:** Run the existing CI nginx loop from `deploy.yml` job `test` (step "nginx-Konfiguration pruefen") locally with an empty `nginx/htpasswd.monitoring`. Expected: `nginx -t` OK for both hosts.
- [ ] **Step 5: Commit** — the merge commit, message `Merge origin/main into feat/int-prod-deployment`.

### Task 2: Monitoring subdomains switchable per server

**Files:**
- Create: `nginx/templates/monitoring/monitoring.conf.template` (server blocks for `kuma.${PUBLIC_HOST}` and `netdata.${PUBLIC_HOST}`, incl. their port-80 ACME handling)
- Create: `nginx/templates/monitoring/redirects.inc.template` (`/kuma`, `/netdata` → subdomain redirects)
- Create: `nginx/docker-entrypoint.d/40-monitoring-toggle.sh`
- Create: `scripts/check_nginx_config.sh`
- Modify: `nginx/templates/sites/default.conf.template` (remove kuma/netdata parts; inside server block 4 add `include /etc/nginx/monitoring/redirects*.inc;`; remove kuma/netdata from port-80 `server_name`)
- Modify: `nginx/nginx.conf` (http level: `include /etc/nginx/monitoring/monitoring*.conf;`)
- Modify: `docker-compose.yml` (nginx: env `MONITORING_SUBDOMAINS: ${MONITORING_SUBDOMAINS:-false}`, mount `./nginx/docker-entrypoint.d/40-monitoring-toggle.sh:/docker-entrypoint.d/40-monitoring-toggle.sh:ro`)
- Modify: `.env.example` (document `MONITORING_SUBDOMAINS=false`, INT sets `true`)
- Modify: `.github/workflows/deploy.yml` job `test`: replace the inline nginx loop with `./scripts/check_nginx_config.sh`

**Interfaces:**
- Produces: `.env` key `MONITORING_SUBDOMAINS` (`true` = keep monitoring files, anything else = delete them); `/docker-entrypoint.d/40-monitoring-toggle.sh` (idempotent, no args, reads `MONITORING_SUBDOMAINS`, deletes `/etc/nginx/monitoring/*` unless `true`; runs after the image's `20-envsubst-on-templates.sh` by name order); `scripts/check_nginx_config.sh` (no args, needs Docker, exit 0 = all checks passed).

Globs in `include` are deliberate: nginx accepts a glob that matches nothing, so PROD (files deleted) and INT (files present) share one config.

- [ ] **Step 1: Write the failing check** — `scripts/check_nginx_config.sh` runs the nginx image named in `docker-compose.yml` (same `docker run` as the current CI loop, plus the toggle script mounted into `/docker-entrypoint.d/` and `NGINX_ENVSUBST_FILTER='^PUBLIC_HOST$'`) for two cases and asserts:
  - INT: `PUBLIC_HOST=projekthfh.tech MONITORING_SUBDOMAINS=true` → `nginx -t` OK; `nginx -T` contains `server_name kuma.projekthfh.tech;`, `server_name netdata.projekthfh.tech;`, `server_name projekthfh.tech localhost;`, `return 301 https://kuma.projekthfh.tech/;`.
  - PROD: `PUBLIC_HOST=v2202610444932546348.hotsrv.de`, `MONITORING_SUBDOMAINS` unset → `nginx -t` OK; `nginx -T` contains `server_name v2202610444932546348.hotsrv.de localhost;` and neither `kuma.` nor `netdata.`.
  - Creates a temporary empty `nginx/htpasswd.monitoring` if absent and removes it afterwards; calls `./scripts/generate_dev_cert.sh` if `nginx/certs/fullchain.pem` is missing.
- [ ] **Step 2:** Run `./scripts/check_nginx_config.sh`. Expected: FAIL in the PROD case (`kuma.` found).
- [ ] **Step 3:** Implement the file split, toggle script, nginx.conf/compose/.env.example/deploy.yml changes listed above.
- [ ] **Step 4:** Run `./scripts/check_nginx_config.sh`. Expected: both cases PASS.
- [ ] **Step 5:** Run `docker compose --profile sso --profile monitoring config --quiet`. Expected: silent.
- [ ] **Step 6: Commit** — `feat(nginx): monitoring subdomains only where MONITORING_SUBDOMAINS=true`

### Task 3: Deploy script hardening for both servers

**Files:**
- Modify: `.github/workflows/deploy-server.yml` (step "Deploy over SSH")

**Interfaces:**
- Consumes: Task 2's `MONITORING_SUBDOMAINS` and `/docker-entrypoint.d/40-monitoring-toggle.sh`.

- [ ] **Step 1:** In the `.env` check: keep the hard-required list unchanged; add a soft check that emits `::warning::` (no exit) when `KEYCLOAK_ADMIN_CLIENT_SECRET` is missing or `change-me` (text: `Benutzerverwaltung in der App funktioniert ohne KEYCLOAK_ADMIN_CLIENT_SECRET nicht.`).
- [ ] **Step 2:** Before `docker compose ... pull`: if `nginx/htpasswd.monitoring` is a directory, fail with `::error::nginx/htpasswd.monitoring ist ein Ordner - entfernen und scripts/setup_monitoring.sh ausfuehren.`; if it does not exist, create it empty with mode `644`.
- [ ] **Step 3:** In the re-render block after `up -d`: after `20-envsubst-on-templates.sh`, also run `docker compose exec -T nginx /docker-entrypoint.d/40-monitoring-toggle.sh`, then `nginx -t` and reload as today.
- [ ] **Step 4: Verify** — `docker run --rm -v "$PWD:/repo" -w /repo rhysd/actionlint:latest -color` Expected: no findings in `deploy.yml`, `deploy-server.yml`. Copy the SSH `script:` block to a scratch file, replace `${{ … }}` with dummy values, run `bash -n`. Expected: no syntax error.
- [ ] **Step 5: Commit** — `feat(deploy): htpasswd placeholder, monitoring toggle on reload, warn on missing admin secret`

### Task 4: ETL — stage the CSV on INT and PROD

**Files:**
- Modify: `.github/workflows/GetDataFromAPI.yml`

**Interfaces:**
- Produces: job `stage` (replaces the branch's `load`), `needs: import`, `if: github.ref == 'refs/heads/main'` (and implicitly only after `import`, i.e. `schedule`/`workflow_dispatch`), matrix `{stage: INT, suffix: "", enabled: true}` and `{stage: PROD, suffix: _PROD, enabled: ${{ vars.PUBLIC_HOST_PROD != '' }}}`, `environment: ${{ matrix.stage }}`.

- [ ] **Step 1:** In `import`, keep main's "Stage CSV in db/temp" step and add an `actions/upload-artifact@v7` step that uploads `db/temp/pflegestellen.csv` as `staged-csv-${{ github.run_id }}` (retention 1 day). Remove main's "Prepare database server" and "Copy CSV to database server" steps from `import`.
- [ ] **Step 2:** In `stage`: `actions/checkout@v7` is not needed; download `staged-csv-${{ github.run_id }}` to `db/temp/`, then main's "Prepare database server" (ssh) and "Copy CSV to database server" (scp) steps, each with `if: ${{ matrix.enabled }}` and `host/port/username/key` from `secrets[format('SSH_…{0}', matrix.suffix)]`, `port` default `22`. Keep the branch's notice step for the disabled case and main's failure summary text, prefixed with `${{ matrix.stage }}`.
- [ ] **Step 3: Verify** — actionlint as in Task 3. Expected: no findings. `pytest -q`. Expected: pass.
- [ ] **Step 4: Commit** — `feat(etl): stage CSV on INT and PROD (server cron imports)`

### Task 5: Documentation

**Files:**
- Modify: `docs/BETRIEB.md`, `nginx/README.md`, `README.md`

- [ ] **Step 1:** `docs/BETRIEB.md` —
  - replace `<DOMAIN_PROD>` / `<host>` with `v2202610444932546348.hotsrv.de`; note `SSH_PORT_PROD=2223`, internal IP `10.241.155.111`, port 80 forward, 443 TLS passthrough, no DNS work;
  - INT row "Daten": "aktueller Datenbestand, bleibt unverändert"; remove the step "auf INT die echten Nutzer durch Testnutzer ersetzen";
  - 3.3.4: dump/restore `pflegedb` only, Keycloak starts fresh;
  - replace "`backup.sh` liegt bisher nur auf INT" with daily `scripts/backup_db.sh` via cron (local dumps; HFH backs up the container — confirm it includes `/var/backups/pl2-hfh`); quarterly restore test on a throwaway machine, not INT;
  - add `sudo ./scripts/setup_import_cron.sh` to the PROD setup;
  - add "Docker läuft im Container" as go/no-go check at the top of Phase 1;
  - add `MONITORING_SUBDOMAINS` (INT `true`, PROD unset) and "Monitoring nur auf INT; PROD prüft `uptime.yml`";
  - note: nginx on PROD sees the HFH proxy IP instead of client IPs.
- [ ] **Step 2:** `nginx/README.md` / `README.md` — replace statements that `projekthfh.tech` is the only host; document the monitoring toggle and `scripts/check_nginx_config.sh`.
- [ ] **Step 3: Verify** — `git grep -n "DOMAIN_PROD\|Testnutzer\|backup.sh liegt" -- docs README.md nginx ':!docs/superpowers'` Expected: no hits.
- [ ] **Step 4: Commit** — `docs(betrieb): concrete PROD values for the HFH server`

### Task 6: PR and INT verification

- [ ] **Step 1 (user, B0):** on INT add `MONITORING_SUBDOMAINS=true` to `/opt/pl2-hfh/.env` before the PR's `deploy-int` runs.
- [ ] **Step 2:** Push and open the PR against `main`. Expected green: `test`, `E2E (Playwright)`, `GetDataFromAPI / validate`, `deploy-int / deploy`. `deploy-prod` does not run on a PR.
- [ ] **Step 3:** Verify INT: `curl -fsS https://projekthfh.tech/healthz` → ok; `curl -s -o /dev/null -w '%{http_code}\n' https://kuma.projekthfh.tech/` → `401`; `curl -sI https://projekthfh.tech/kuma | grep -i location` → `https://kuma.projekthfh.tech/`.

---

## Part B — GitHub settings (manual, user)

- [ ] **B0 (before the PR deploys):** INT `.env`: `MONITORING_SUBDOMAINS=true`.
- [ ] **B1:** Settings → Environments: `INT` (no rules); `PROD` with *Deployment branches* = `main` only.
- [ ] **B2:** Environment `PROD` → Secrets: `SSH_HOST_PROD=v2202610444932546348.hotsrv.de`, `SSH_PORT_PROD=2223`, `SSH_USER_PROD=<user>-prod`, `SSH_PRIVATE_KEY_PROD=<private key from C2>`.
- [ ] **B3:** Settings → Secrets → Dependabot: copies of `SSH_HOST`, `SSH_USER`, `SSH_PRIVATE_KEY` (and `SSH_PORT` if set).
- [ ] **B4:** Ruleset on `main`: require PR; required checks `test` and `deploy-int / deploy`; "Require branches to be up to date before merging".
- [ ] **B5 (last, after C6):** Repo variable `PUBLIC_HOST_PROD=v2202610444932546348.hotsrv.de`.
- No new GitHub runner.

## Part C — HFH server (manual, user; commands in `docs/BETRIEB.md`)

- [ ] **C1 Go/no-go:** `docker run --rm hello-world` and a compose stack with a named volume work inside the container — if not, stop and ask HFH for nesting or a VM. Also: amd64, ≥2 vCPU / ≥4 GB RAM / ≥20 GB free, NTP active, outbound to ghcr.io, github.com, Let's Encrypt, download.docker.com. Ask HFH IT: contact/root, patch windows, data-protection owner, container backup includes `/var/backups/pl2-hfh`.
- [ ] **C2 Base (root):** updates + `unattended-upgrades`, Docker Engine + compose plugin, user `<user>-prod` in group `docker`, `/opt/pl2-hfh` owned by it, `certbot`; new ed25519 key `github-actions-prod` → `authorized_keys` (600); sshd `PasswordAuthentication no`, `PermitRootLogin no`.
- [ ] **C3 App:** checkout in `/opt/pl2-hfh`, `./scripts/generate_dev_cert.sh`; `.env` (600) from `.env.example`, all secrets new, `APP_PUBLIC_URL`/`ALLOWED_ORIGINS=https://v2202610444932546348.hotsrv.de`, `KC_HOSTNAME=https://v2202610444932546348.hotsrv.de/idp`, `OIDC_ISSUER=https://v2202610444932546348.hotsrv.de/idp/realms/hfh-pflege`, `MONITORING_SUBDOMAINS` unset; certbot webroot `--cert-name v2202610444932546348.hotsrv.de`, then `certbot renew --dry-run`.
- [ ] **C4 Data:** `docker compose up -d app-db`; on INT `docker compose exec -T app-db pg_dump -U pl2 -Fc pflegedb > app.dump` → scp → on PROD `docker compose exec -T app-db pg_restore -U pl2 -d pflegedb --clean --if-exists < app.dump`; delete the dumps on both servers.
- [ ] **C5 Keycloak:** fresh start (realm import), client secrets of `pflege-finder` and `pflege-finder-admin` into `.env`, `./keycloak/configure.sh`, personal admins with OTP, redirect URIs/web origins on the PROD host.
- [ ] **C6 Cron:** `sudo ./scripts/setup_import_cron.sh`; daily `scripts/backup_db.sh` via `/etc/cron.d/pl2-hfh-backup`.
- [ ] **C7 Switch on:** B5, then Actions → "Build & Deploy" → *Run workflow* with the full SHA of current `main`. Check `curl -fsS https://v2202610444932546348.hotsrv.de/healthz`, HSTS header, `/idp/admin/` → `404`, login and roles in the browser. Only then share the address.
