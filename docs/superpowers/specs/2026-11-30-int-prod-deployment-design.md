# INT + PROD deployment (HFH server) — design

Date: 2026-11-30 · Branch: `feat/int-prod-deployment`

## Intent and why

Until now the app ran only on the team's own Linux server (`projekthfh.tech`)
because the HFH did not have a server for us yet. The HFH has now provisioned
one. From here on:

- **INT** = the existing own server. Gets every PR and every merge to `main`.
  Keeps its current data and users as they are (no clean-up after go-live).
- **PROD** = the new HFH server. Gets only merges to `main` (after INT was green
  with the same commit), plus manual rollbacks. Real data, real users.

Success: a merge to `main` lands on PROD automatically and safely; the HFH
address `https://v2202610444932546348.hotsrv.de` serves the app with a valid
Let's Encrypt certificate and working Keycloak login; INT keeps working exactly
as today.

## Goals

- One deploy mechanism for both servers (same script, different secrets).
- PROD never runs code that did not first pass on INT with the same commit.
- PROD can be rolled back to an earlier `main` commit without rebuilding.
- All features that exist on `main` today (mail history, Keycloak user
  administration service account, server-side CSV import cron, DB backup,
  monitoring) work on PROD or are deliberately INT-only.

## Non-goals

- No self-hosted GitHub runner, no pull-based deploy (see Approaches).
- No HFH-managed reverse proxy/TLS — HFH does TLS passthrough, we terminate TLS.
- No change to how the app itself works.
- No Kubernetes, no new hosting provider.

## Anti-goals (would count as failure even if it "works")

- PR code (or fork code) can reach PROD.
- Any INT secret, key or password is reused on PROD.
- A deploy overwrites/deletes the server `.env`.
- INT behaviour (hostname, monitoring subdomains, deploy on PR) regresses.
- PROD exposes the Keycloak admin console or master realm publicly.

## Constraints (facts from HFH and from checks on 2026-11-30)

- Hostname: `v2202610444932546348.hotsrv.de` → `62.83.74.19` (public, shared
  IPv4). No own DNS entries/subdomains possible.
- Port 80 for this hostname is forwarded to the container `10.241.155.111:80`.
- Port 443 is **TLS passthrough** (SNI-based) to `10.241.155.111:443` → our
  nginx holds the certificate; certbot (HTTP-01 webroot) works as on INT.
- SSH reachable from outside on port **2223** (checked: 2223, 80, 443 open).
- No CAA record on `hotsrv.de` → Let's Encrypt allowed.
- The HFH machine is a **container** (per earlier HFH info). Docker inside it
  must be verified (nesting / overlay storage driver).
- Because of passthrough, nginx sees HFH's proxy IP, not the client IP.
  Accepted (logs only; no IP-based rate limits exist today).
- Mail is sent via `mailto:` links in the browser — no SMTP config needed.

## Approaches (decided)

| | Approach | Trade-off |
|---|---|---|
| **1 (chosen)** | GitHub-hosted runners deploy over SSH (port 2223) | Already built on this branch, nothing to run on the server, same script for INT/PROD, gated by INT. Cost: a PROD deploy key lives in GitHub (scoped to Environment `PROD`, branch `main`). |
| 2 | Self-hosted runner on the HFH server | No inbound SSH, but an extra service to patch, and runner isolation must guarantee PR code never runs there. Solves a problem we don't have (SSH works). |
| 3 | Server polls GHCR (pull-based) | Simplest server side, but no deploy feedback in GitHub and "PROD only after INT green" can't be enforced. |

Chosen by the user: **1**. Second call (mine, stated in conversation): build
on the existing branch and bring it up to date with `main`, don't start over.

## Design

### Part A — Source code (this repo)

Starting point: branch `feat/int-prod-deployment` (commits `8cc628d`,
`c46c86c`) already contains `deploy.yml` (env-guard → test → build →
deploy-int → deploy-prod), the reusable `deploy-server.yml`, the nginx
`${PUBLIC_HOST}` template, PROD-aware `uptime.yml` / `GetDataFromAPI.yml`,
certbot hook and `docs/BETRIEB.md`. The branch forked at `39ef019`; `main` has
moved ~40 commits on (#85 import cron, AP5 mail history, Keycloak admin client,
Playwright e2e, backup script, Uptime Kuma/Netdata).

1. **Bring the branch up to date with `origin/main`** (rebase or merge —
   builder's call) and resolve conflicts, keeping everything `main` added.
2. **nginx template + monitoring subdomains.** `main` added
   `kuma.projekthfh.tech` / `netdata.projekthfh.tech` server blocks and
   `/kuma`, `/netdata` redirects to the file this branch turned into
   `nginx/templates/sites/default.conf.template`. Requirement:
   - INT renders exactly what INT serves today (main host + kuma/netdata
     subdomains with basic auth).
   - PROD renders **no** subdomain blocks and no redirects to
     `*.projekthfh.tech` (no subdomains possible on hotsrv.de).
   - Must be switchable by server config, not by branch. Proposed (my call):
     the subdomain blocks move to their own template that is only active when
     a `.env` switch (e.g. `MONITORING_SUBDOMAINS=true`) is set; derived
     hostnames are `kuma.${PUBLIC_HOST}` / `netdata.${PUBLIC_HOST}`. Builder
     may choose another mechanism that meets the requirement.
   - The `nginx -t` CI step must test both renderings (INT with monitoring,
     PROD-like without).
3. **`htpasswd.monitoring` bind mount.** On a server without the file, Docker
   creates a directory in its place. Make the mount safe for PROD (e.g. mount
   only when monitoring is on, or ship a harmless default) — builder's call.
4. **`deploy-server.yml` required keys.** Add `KEYCLOAK_ADMIN_CLIENT_SECRET`
   (and `KEYCLOAK_ADMIN_CLIENT_ID` if required at startup) to the `.env`
   check, matching what the app on `main` requires.
5. **`GetDataFromAPI.yml`.** `main`'s version scp's the CSV to INT only (no
   port). Must stage the CSV on **both** servers (INT always, PROD only when
   `vars.PUBLIC_HOST_PROD` is set), using the `_PROD` secrets and
   `SSH_PORT{,_PROD}`. The import itself stays the server cron
   (`scripts/import_latest_centers.sh`).
6. **`uptime.yml`.** Checks both hosts (already on branch); keep after
   rebase.
7. **Docs.** Update `docs/BETRIEB.md` with the concrete PROD values
   (hostname, port 2223, internal IP, passthrough, no subdomains, client IP
   caveat), add the import cron + backup cron to the PROD setup, and fix the
   statement "backup.sh only on INT" (it is now `scripts/backup_db.sh`).
   Remove the step "replace real users on INT with test users" and the
   "Testdaten und Testnutzer" row — INT stays as is.
   Update `README.md`/`nginx/README.md` where they say `projekthfh.tech` is
   the only host.
8. CI stays green: `ruff`, `pytest`, Playwright e2e, `nginx -t` for both
   hosts.

### Part B — GitHub repository settings (done by hand by the user)

- Environments: `INT` (no rules), `PROD` (deployment branches: `main` only).
- Environment `PROD` secrets: `SSH_HOST_PROD` = `v2202610444932546348.hotsrv.de`
  (or `62.83.74.19`), `SSH_PORT_PROD` = `2223`, `SSH_USER_PROD`,
  `SSH_PRIVATE_KEY_PROD` (new ed25519 key, never the INT key).
- Existing INT secrets/variables unchanged (`SSH_HOST`, `SSH_USER`,
  `SSH_PRIVATE_KEY`, `PUBLIC_HOST`, `ZQP_API_URL`).
- Dependabot secrets: copies of the INT SSH secrets, so Dependabot PRs can
  deploy to INT.
- Ruleset on `main`: PR required; required checks `test` and
  `deploy-int / deploy`; branch must be up to date before merging.
- Variable `PUBLIC_HOST_PROD` = `v2202610444932546348.hotsrv.de` — set **last**;
  it is the on-switch for deploy-prod, PROD uptime and PROD CSV staging.
- No new GitHub runner.

### Part C — HFH server (done by hand, following `docs/BETRIEB.md`)

1. **Read-only checks:** OS/arch (amd64), CPU/RAM/disk, NTP, whether Docker
   can run inside this container, outbound access to ghcr.io, github.com,
   Let's Encrypt, download.docker.com; who at HFH has root, backups,
   patch windows, data protection responsibility.
2. **Base setup (root):** updates + unattended-upgrades, Docker Engine +
   compose plugin, deploy user `<user>-prod` in group `docker`,
   `/opt/pl2-hfh`, certbot, SSH hardening (keys only, no root login),
   firewall per HFH rules (inbound 2223/80/443 only).
3. **App setup:** repo checkout in `/opt/pl2-hfh`, temporary self-signed cert,
   `.env` from `.env.example` with **all new secrets** and
   `APP_PUBLIC_URL=https://v2202610444932546348.hotsrv.de` (plus matching
   `ALLOWED_ORIGINS`, `KC_HOSTNAME`, `OIDC_ISSUER`), certbot webroot with
   `--cert-name v2202610444932546348.hotsrv.de` + `renew --dry-run`, Keycloak
   first start (realm import, client secrets for `pflege-finder` and
   `pflege-finder-admin`, `keycloak/configure.sh`, personal admins with OTP).
4. **Cron jobs:** `scripts/setup_import_cron.sh` (Sunday 02:00 UTC import);
   daily `scripts/backup_db.sh`. Off-server copy: **HFH backs up the
   container** (user's answer), so the local dumps in `/var/backups/pl2-hfh`
   are covered by that — no own transfer step. The daily `pg_dump` still runs
   (my call): a snapshot of a running Postgres data directory may not be
   restorable, a dump is.
5. **Data (user's answer): copy only `pflegedb` once from INT to PROD.**
   INT holds real data today. One-time `pg_dump -Fc` of `pflegedb` on INT →
   `scp` → `pg_restore --clean --if-exists` on PROD's `app-db` before the
   first full start; delete the dump files on both servers afterwards.
   Keycloak is **not** copied — real users get new accounts on PROD.
   **INT is left as is** after go-live (user's decision): its data, Keycloak
   users and mail history stay untouched. Neither the plan nor
   `docs/BETRIEB.md` includes a step to clean up INT.
6. **Switch on:** set `PUBLIC_HOST_PROD`, run "Build & Deploy" manually with
   the current `main` SHA, check `/healthz`, HSTS, `/idp/admin/` → 404, login
   and roles in the browser; only then share the address.

## Calls made after the builder check (mine — correct if wrong)

- **Monitoring (Uptime Kuma, Netdata) is INT-only.** PROD is watched by
  `uptime.yml` and, optionally, a Kuma monitor on INT pointing at PROD's
  `/healthz`. Netdata needs `pid: host`/`SYS_ADMIN`, likely unavailable in the
  HFH container. Document this as deliberate in `docs/BETRIEB.md`.
- **Docker-in-container is a go/no-go gate** at the very start of Part C. If
  `docker run hello-world` and a compose stack with named volumes don't work,
  stop and ask HFH to enable nesting or provide a VM. No Podman/vfs rewrite of
  the deploy path.
- **No PROD data on INT.** The quarterly restore test (from a local dump) moves off INT (to a
  throwaway machine/local Docker); `docs/BETRIEB.md` gets rewritten
  accordingly.
- **Keycloak on PROD starts fresh** (realm import, new client secrets, new
  admins). No Keycloak DB dump is copied from INT — it would carry INT client
  secrets, realm keys and admin credentials (anti-goal).

## Left to the builder

- Rebase vs. merge, and conflict resolution details.
- Exact mechanism for INT-only monitoring vhosts and the htpasswd mount
  (within the requirements in A.2/A.3).
- Wording/structure of doc updates.

## Answered by the user (2026-11-30)

- INT holds real data → copy only `pflegedb` to PROD; Keycloak starts fresh.
- Off-server backup → HFH already backs up the container.

## Still to confirm with HFH IT (part of the C.1 checks, not blocking the code)

- Root access / contact person, patch windows, data-protection responsibility.
- That their container backup includes `/var/backups/pl2-hfh` and how a
  restore is requested.
