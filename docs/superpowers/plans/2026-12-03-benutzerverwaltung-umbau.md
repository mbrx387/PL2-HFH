# Benutzerverwaltung in der App – Umsetzungsplan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Admins erledigen alle Kontoaufgaben (anlegen, Gruppe, Passwort/OTP, entsperren, sperren, löschen) komfortabel in der App, ohne SSH-Tunnel zur Keycloak-Konsole – vorführbar am Fr 11.12.2026 auf PROD.

**Architecture:** Drei Etappen = drei PRs. Etappe 1 repariert PR #104 auf Inaras Branch (Admin-Prüfung nur bei `/api/admin/*`, sofortiger Rechte-Widerruf über die App-DB). Etappe 2 erweitert das Backend (schnelle Liste mit Status, neue Aktionen, Protokoll). Etappe 3 baut die Oberfläche in Layout A als eigenes Skript `app/static/js/users.js`.

**Tech Stack:** FastAPI, Starlette-Sessions, httpx gegen die Keycloak 26.8.2 Admin REST API, SQLAlchemy (PostgreSQL, Tests mit SQLite), Vanilla JS ohne Build, CSS-Tokens aus `app/static/css/style.css`, pytest.

**Spec:** `docs/superpowers/specs/2026-12-03-benutzerverwaltung-umbau-design.md`

## Global Constraints

- Service Account nur `view-users`, `manage-users`, `query-groups`; kein `realm-admin`, kein `view-events`.
- Nur Realm `hfh-pflege`; nur Gruppen `Lesend`, `Redaktion`, `Admins` (`GROUPS` in `app/keycloak_admin.py`).
- Normale Seiten und `/api/*` außerhalb `/api/admin/*` lösen **keine** Keycloak-Anfrage aus.
- Nie ein Passwort in Log, Protokoll oder URL; Passwort-Antworten mit `Cache-Control: no-store`.
- Keine Aktion am eigenen Konto; Service-Accounts (`serviceAccountClientId` gesetzt oder Benutzername beginnt mit `service-account-`) sind unsichtbar und geschützt.
- Feature-Schalter `KEYCLOAK_ADMIN_ENABLED` (Default `false`); auf PROD erst nach Etappe 3 einschalten.
- Neue Tabellen beim App-Start mit PostgreSQL-Advisory-Lock anlegen (Muster `ensure_mail_history_table`), Lock-ID `5_020_002`.
- Stil: deutsche Kommentare/Meldungen, in Python-Strings ASCII-Umschrift (`ungueltig`); **keine** `# ANFANG/ENDE … ISSUE`-Markierungen.
- CSP `script-src 'self'`: kein Inline-JS, keine Inline-Event-Handler.
- Jeder PR braucht grüne Checks `test`, `e2e`, `deploy-int / deploy`; Merge per Squash nur nach OK des Users.

## Review Focus

1. Sitzungen, die vor dem Deploy entstanden sind (ohne `login_at`), führen einmal sauber zum Login, nicht zu einem Fehler. → Test in Task 2.
2. Keycloak nicht erreichbar: nur die Benutzer-Ansicht zeigt einen Hinweis, Verzeichnis/Datenpflege laufen weiter. → Tests in Task 1 und Task 5.
3. Konten **ohne** App-Gruppe (z. B. per Konsole angelegt) erscheinen in der Liste und lassen sich einer Gruppe zuordnen. → Tests in Task 5 und Task 6.
4. Groß-/Kleinschreibung: Keycloak speichert Benutzernamen klein; Löschbestätigung „Inara“ für `inara` muss passen, Anlegen mit `Inara` ergibt `inara`. → Test in Task 7.
5. Schreibfehler im Protokoll (DB kurz weg) darf eine erfolgreiche Keycloak-Aktion nicht als Fehler melden. → Test in Task 4.

---

# Etappe 1 – PR #104 reparieren

Branch: `60-+-53-benutzerverwaltung-in-der-app-über-die-keycloak-admin-api` (liegt in `mbrx387/PL2-HFH`, kein Fork). Vorbereitung: `git fetch origin && git switch "60-+-53-benutzerverwaltung-in-der-app-über-die-keycloak-admin-api" && git merge origin/main` (Konflikt in `app/requirements.txt` → Stand von `main`). Tests: `.venv/bin/python -m pytest`.

### Task 1: Admin-Prüfung nur noch bei `/api/admin/*`

**Files:**
- Modify: `app/auth.py` (Prüfblock in `LoginRequiredMiddleware.dispatch` und `validate_keycloak_session` entfernen)
- Modify: `app/routers/admin.py` (`require_admin_session`, neue `verify_admin_account`)
- Modify: `tests/test_admin_recovery.py` (Mocks umstellen)
- Test: `tests/test_admin_access.py` (neu)

**Interfaces:**
- Produces: `async def verify_admin_account(user_id: str) -> bool` in `app/routers/admin.py` – fragt Keycloak frisch: `users/{id}` ist `enabled` **und** `kc.user_groups(id)` enthält eine Gruppe `Admins`. `HTTPException(404)` → `False`; Keycloak nicht erreichbar → `HTTPException(503)` durchreichen. Fragt **nie** `users/{id}/sessions` ab.
- Produces: `require_admin_session` ruft `verify_admin_account(user["sub"])`; `False` → `HTTPException(403, "Admin-Rechte in Keycloak nicht mehr vorhanden - bitte neu anmelden")`.

- [ ] **Step 1: Tests** in `tests/test_admin_access.py` (Hilfsfunktion `_admin_app(make_app)` mit `AUTH_ENABLED=true`, OIDC-Testwerten wie in `tests/test_admin_recovery.py`, `KEYCLOAK_ADMIN_ENABLED=true`, `KEYCLOAK_ADMIN_CLIENT_SECRET=admin-test`; Login über gepatchtes `oauth.keycloak.authorize_access_token`):
  - `test_pages_do_not_call_keycloak_when_admin_enabled`: `KeycloakAdmin.__aenter__` gepatcht auf `raise AssertionError`; `GET /` und `GET /api/centers` → 200.
  - `test_admin_api_rejects_account_no_longer_admin`: `verify_admin_account` → `False`; `GET /api/admin/users` → 403, `detail` enthält `"neu anmelden"`.
  - `test_admin_api_503_when_keycloak_down`: `verify_admin_account` wirft `HTTPException(503)`; `GET /api/admin/users` → 503; `GET /` → 200.
  - `test_verify_admin_account_checks_enabled_and_group`: FakeKC – `enabled=False` → `False`; Gruppen ohne `Admins` → `False`; beides erfüllt → `True`; `request` wirft `HTTPException(404)` → `False`.
  - `test_verify_admin_account_never_reads_sessions`: FakeKC wirft `AssertionError` bei Pfaden mit `/sessions`; echtes `verify_admin_account` → `True`.
- [ ] **Step 2:** `.venv/bin/python -m pytest tests/test_admin_access.py -q` → FAIL (`verify_admin_account` fehlt).
- [ ] **Step 3: Umsetzen.** In `tests/test_admin_recovery.py` `monkeypatch.setattr("app.auth.validate_keycloak_session", …)` durch `monkeypatch.setattr(admin, "verify_admin_account", AsyncMock(return_value=True))` ersetzen; `assert bool(validate.await_count) is enabled` streichen.
- [ ] **Step 4:** `.venv/bin/python -m pytest -q` → alle grün.
- [ ] **Step 5: Commit** `fix(admin): Keycloak-Pruefung nur bei Admin-Aufrufen statt bei jeder Anfrage`.

### Task 2: Sofortiger Rechte-Widerruf über die App-Datenbank

**Files:**
- Create: `app/user_admin_models.py`
- Modify: `app/main.py` (lifespan: `ensure_user_admin_tables(engine)` nach `ensure_manual_maintenance_columns(engine)`)
- Modify: `app/auth.py` (Callback setzt `login_at`; Middleware prüft Widerruf)
- Modify: `app/routers/admin.py` (Aktionen rufen `revoke_access`)
- Modify: `app/static/js/main.js` (`api()`: 401 → Seite neu laden)
- Test: `tests/test_access_revocation.py` (neu)

**Interfaces:**
- Produces in `app/user_admin_models.py`:
  - `class UserAccessRevocation(Base)`: Tabelle `user_access_revocation`, `user_id: String(64)` PK, `revoked_at: DateTime(timezone=True)` not null.
  - `def ensure_user_admin_tables(engine: Engine) -> None` – legt alle Tabellen dieses Moduls mit `pg_advisory_xact_lock(5_020_002)` an (`checkfirst=True`).
  - `def revoke_access(user_id: str) -> None` – Upsert `revoked_at = datetime.now(UTC)`.
  - `def access_revoked_since(user_id: str, login_at: datetime) -> bool`.
- Produces in `app/auth.py`: `def login_timestamp() -> str` (ISO-8601 UTC) – vom Callback genutzt für `request.session["user"]["login_at"]`; im Test patchbar.

- [ ] **Step 1: Tests** in `tests/test_access_revocation.py` (Auth an, Admin-Schalter aus):
  - `test_revocation_after_login_redirects_page`: Login, `revoke_access("actor")`, `GET /` (`follow_redirects=False`) → 307 nach `/auth/login?next=%2F`; nächster `GET /` → wieder Redirect (Sitzung geleert).
  - `test_revocation_after_login_api_401`: `GET /api/centers` → 401, `detail == "Bitte neu anmelden"`.
  - `test_revocation_before_login_has_no_effect`: `revoke_access` vor dem Login → `GET /` 200.
  - `test_session_without_login_at_forces_relogin` (Review Focus 1): `login_timestamp` auf `lambda: ""` gepatcht → nach Login `GET /` 307 zum Login, kein 500.
  - `test_admin_actions_revoke_target` (Admin-Schalter an, FakeKC, `verify_admin_account` → `True`): `PUT /api/admin/users/{id}/enabled {"enabled": false}`, `PUT …/group`, `POST …/logout`, `POST …/reset-otp`, `POST …/reset-password` → danach jeweils `access_revoked_since(uid, zeitpunkt_vor_aktion)` ist `True`.
- [ ] **Step 2:** `.venv/bin/python -m pytest tests/test_access_revocation.py -q` → FAIL (Modul fehlt).
- [ ] **Step 3: Umsetzen.** Middleware nach dem `if not user`-Zweig: `login_at` fehlt/nicht parsebar **oder** `access_revoked_since(...)` → `request.session.clear()`; Pfad beginnt mit `/api/` → `JSONResponse({"detail": "Bitte neu anmelden"}, status_code=401)`, sonst Redirect wie beim fehlenden Login. `revoke_access(uid)` **nach** erfolgreicher Keycloak-Aktion bei: deaktivieren, Gruppe ändern, Sitzungen beenden, OTP-Reset, Passwort-Reset. In `api()` vor dem JSON-Parsen: Status 401 → `window.location.reload()` und Fehler „Sitzung abgelaufen – bitte erneut anmelden.“.
- [ ] **Step 4:** `.venv/bin/python -m pytest -q` → alle grün.
- [ ] **Step 5: Commit** `feat(auth): Rechteaenderungen wirken sofort (Widerruf ueber App-DB)`.

### Task 3: PR #104 aufräumen und Lücken schließen

**Files:**
- Modify: alle Dateien des PR mit Markierungen: `.env.example`, `app/auth.py`, `app/config.py`, `app/main.py`, `app/routers/admin.py`, `app/static/js/main.js`, `app/templates/index.html`, `tests/conftest.py`, `tests/test_admin_recovery.py`
- Test: `tests/test_admin_recovery.py` (ergänzen)

**Interfaces:**
- Produces: `POST /api/admin/users/{id}/reset-password` antwortet bei fehlgeschlagenem Logout mit 200 und `{"id", "temporary_password", "warning": "Sitzungen konnten nicht beendet werden"}`; das Frontend zeigt `warning` im Passwort-Dialog.

- [ ] **Step 1: Tests** in `tests/test_admin_recovery.py`:
  - `test_create_user_returns_generated_password`: FakeKC; `POST /api/admin/users` (`username`, `email`, `group="Lesend"`) → 201, `len(temporary_password) >= 32`, `cache-control == "no-store"`, an Keycloak gesendetes `credentials[0]` hat `value == temporary_password` und `temporary is True`.
  - `test_service_account_is_hidden_and_protected`: Konto `service-account-pflege-finder-admin` fehlt in `GET /api/admin/users`; `POST …/logout` darauf → 403.
  - `test_reset_password_logout_failure_still_returns_password`: FakeKC wirft bei `POST users/{id}/logout` `HTTPException(503)` → 200 mit `temporary_password` und `warning`.
  - `test_no_issue_markers_left`: in den oben genannten Dateien kein Treffer für `ANFANG NEU`, `ENDE NEU`, `ANFANG GE`, `ENDE GE`.
- [ ] **Step 2:** `.venv/bin/python -m pytest tests/test_admin_recovery.py -q` → FAIL.
- [ ] **Step 3: Umsetzen.**
- [ ] **Step 4:** `.venv/bin/python -m pytest -q` → grün; `.venv/bin/ruff check app tests` → sauber.
- [ ] **Step 5: Commit** `refactor(admin): Issue-Markierungen entfernen, Passwort trotz Logout-Fehler anzeigen`; Branch pushen; PR-Beschreibung (Was/Warum/wie getestet) setzen; Inara um Review bitten. Merge (Squash, Autorin Inara) erst nach ihrem OK und dem des Users.

**Danach (User, manuell):** INT-`.env`: `KEYCLOAK_ADMIN_CLIENT_SECRET` ergänzen, `KEYCLOAK_ADMIN_ENABLED=true`, `docker compose up -d app`. PROD bleibt aus.

---

# Etappe 2 – Backend erweitern (Branch `feat/benutzerverwaltung-backend` von `main`)

### Task 4: Protokoll und „zuletzt angemeldet“

**Files:**
- Modify: `app/user_admin_models.py`, `app/auth.py` (Callback ruft `record_login`), `app/routers/admin.py`
- Test: `tests/test_admin_audit.py` (neu)

**Interfaces:**
- Produces in `app/user_admin_models.py`:
  - `class UserLastLogin(Base)`: Tabelle `user_last_login`, `user_id: String(64)` PK, `last_login_at: DateTime(timezone=True)`.
  - `class UserAdminAudit(Base)`: Tabelle `user_admin_audit`; `id` Identity-PK, `created_at` (UTC, Server-Default now), `actor_id String(64)`, `actor_username String(255)`, `action String(40)`, `target_id String(64)`, `target_username String(255)`, `detail String(255)` Default `""`; Index auf `created_at`.
  - `def record_login(user_id: str) -> None` (Fehler nur loggen).
  - `def last_logins(user_ids: list[str]) -> dict[str, datetime]`.
  - `def write_audit(actor: dict, action: str, target_id: str, target_username: str, detail: str = "") -> None` – `actor` = Sitzungs-User (`sub`, `preferred_username`); Fehler geloggt, **nie** geworfen. Ersetzt `audit()`.
  - `def read_audit(limit: int, before: int | None) -> list[dict]` – neueste zuerst; Felder `id, created_at (ISO), actor_username, action, target_username, detail`.
- Produces: `GET /api/admin/audit?limit=50&before=<id>` (`limit` 1–100).
- Feste Aktionsnamen: `create_user`, `update_group`, `update_profile`, `reset_password`, `reset_otp`, `unlock_user`, `logout_user`, `disable_user`, `enable_user`, `delete_user`. `detail` bei `update_group`: `"<alt> → <neu>"` (`–` für keine Gruppe).

- [ ] **Step 1: Tests** in `tests/test_admin_audit.py`:
  - `test_login_records_last_login`: nach Login liegt `last_logins(["actor"])["actor"]` in der letzten Minute.
  - `test_action_writes_audit_without_password`: `POST …/reset-password` → `GET /api/admin/audit` hat genau einen Eintrag `reset_password` mit `actor_username`; das Passwort aus der Antwort kommt in keinem Feld vor.
  - `test_audit_failure_does_not_fail_action` (Review Focus 5): DB-Zugriff in `write_audit` wirft → Aktion trotzdem 200.
  - `test_audit_paging`: 3 Einträge, `limit=2` → 2 neueste; `before=<id des älteren der beiden>` → der älteste.
  - `test_audit_requires_admin`: Rolle `editor` → 403.
- [ ] **Step 2:** `.venv/bin/python -m pytest tests/test_admin_audit.py -q` → FAIL.
- [ ] **Step 3: Umsetzen.**
- [ ] **Step 4:** `.venv/bin/python -m pytest -q` → grün.
- [ ] **Step 5: Commit** `feat(admin): Protokoll und letzte Anmeldung in der App-Datenbank`.

### Task 5: Schnelle Benutzerliste mit Status

**Files:**
- Modify: `app/keycloak_admin.py`, `app/routers/admin.py` (`list_users`)
- Test: `tests/test_admin_users_list.py` (neu)

**Interfaces:**
- Produces in `KeycloakAdmin`:
  - `async def group_members(self, group_id: str) -> list[dict]` (`groups/{id}/members`, `max=1000`, `briefRepresentation=true`).
  - `async def is_locked(self, uid: str) -> bool` (`GET attack-detection/brute-force/users/{uid}`, Feld `disabled`).
  - `async def unlock(self, uid: str) -> None` (`DELETE attack-detection/brute-force/users/{uid}`).
- Produces: `GET /api/admin/users` → Liste von `{id, username, firstName, lastName, email, group, status, setup_pending, last_login, is_self, can_manage}`; `status` ∈ `"deaktiviert" | "gesperrt" | "einrichtung_offen" | "aktiv"` (in dieser Rangfolge); `setup_pending` ⊆ `["UPDATE_PASSWORD", "CONFIGURE_TOTP"]` aus `requiredActions`; `group` ∈ `GROUPS` oder `None`; `can_manage = not is_self`.
- Ablauf: 1× `GET users?briefRepresentation=false&max=1000`, 1× `groups()`, 3× `group_members`, Sperr-Status per `asyncio.gather` mit `asyncio.Semaphore(8)` nur für `enabled`-Konten, `last_logins` aus der DB. Kein `user_groups` pro Konto.

- [ ] **Step 1: Tests** in `tests/test_admin_users_list.py` (FakeKC zählt Aufrufe je Pfadmuster):
  - `test_list_status_ranking`: `enabled=False` → `deaktiviert`; gesperrt → `gesperrt`; `requiredActions=["CONFIGURE_TOTP"]` → `einrichtung_offen`, `setup_pending == ["CONFIGURE_TOTP"]`; sonst `aktiv`; deaktiviert **und** gesperrt → `deaktiviert`.
  - `test_list_includes_users_without_group` (Review Focus 3): Konto ohne Gruppe → `group is None`, `can_manage is True`.
  - `test_list_uses_constant_group_calls`: 20 Konten → genau 3 Aufrufe `groups/*/members`, 0 Aufrufe `users/*/groups`.
  - `test_list_marks_self_and_hides_service_accounts`.
  - `test_list_last_login`: nach `record_login("u1")` hat `u1` ein ISO-`last_login`, andere `None`.
  - `test_list_503_when_keycloak_down` (Review Focus 2): `__aenter__` wirft `HTTPException(503)` → 503; `GET /api/centers` → 200.
- [ ] **Step 2:** `.venv/bin/python -m pytest tests/test_admin_users_list.py -q` → FAIL.
- [ ] **Step 3: Umsetzen.**
- [ ] **Step 4:** `.venv/bin/python -m pytest -q` → grün.
- [ ] **Step 5: Commit** `feat(admin): Benutzerliste mit Status, Gruppe und letzter Anmeldung`.

### Task 6: Admins verwalten Admins, bestehende Aktionen

**Files:**
- Modify: `app/routers/admin.py`, `tests/test_admin_recovery.py` (alte 409-Erwartung für Admin-Ziele → 200)
- Test: `tests/test_admin_rules.py` (neu)

**Interfaces:**
- Produces: `async def target_user(kc, uid: str, request: Request) -> dict` – ersetzt `managed_user` und `recovery_target`: eigenes Konto → 409 `"Eigenes Konto ueber Mein Konto verwalten"`; Service-Account → 403; nicht gefunden → 404. Keine Sperre mehr für Admin-, deaktivierte oder gruppenlose Ziele.
- Produces: `async def ensure_not_last_admin(kc, uid: str) -> None` – Ziel ist einziges `enabled`-Mitglied von `Admins` → 409 `"Der letzte aktive Admin kann nicht entfernt werden"`.
- `PUT /users/{id}/group` mit `{"group": "Lesend"|"Redaktion"|"Admins"|null}` – Herabstufen erlaubt (mit `ensure_not_last_admin`); `PUT /users/{id}/enabled` – beim Deaktivieren `ensure_not_last_admin`, danach Logout; `reset-password`, `reset-otp`, `logout` nutzen `target_user`.

- [ ] **Step 1: Tests** in `tests/test_admin_rules.py`:
  - `test_actions_on_self_rejected` (parametrisiert über alle Aktions-Endpunkte) → 409.
  - `test_admin_can_manage_other_admin`: zwei aktive Admins; Passwort-Reset, Herabstufen auf `Redaktion`, Deaktivieren des anderen → 200.
  - `test_last_active_admin_protected`: Ziel einziges aktives `Admins`-Mitglied → Herabstufen und Deaktivieren 409 (ein Test genügt laut Spec).
  - `test_group_null_removes_access`: `{"group": null}` → 200, App-Gruppen entfernt, `access_revoked_since` wahr.
  - `test_recovery_allowed_for_disabled_or_groupless` (Review Focus 3): Passwort-Reset 200; gruppenloses Konto bekommt per `PUT …/group {"group": "Lesend"}` eine Gruppe.
- [ ] **Step 2:** `.venv/bin/python -m pytest tests/test_admin_rules.py -q` → FAIL.
- [ ] **Step 3: Umsetzen.**
- [ ] **Step 4:** `.venv/bin/python -m pytest -q` → grün.
- [ ] **Step 5: Commit** `feat(admin): Admins verwalten andere Admins, Schutz fuer den letzten Admin`.

### Task 7: Neue Aktionen – anlegen mit Vorname, bearbeiten, entsperren, löschen

**Files:**
- Modify: `app/routers/admin.py`
- Test: `tests/test_admin_actions.py` (neu)

**Interfaces:**
- `POST /api/admin/users`: Body `{username, email, group, firstName?: str (≤100), lastName?: str (≤100)}`; angelegt mit `requiredActions: ["CONFIGURE_TOTP"]`; Antwort 201 `{id, username (wie Keycloak ihn speichert), temporary_password}`.
- `PATCH /api/admin/users/{id}`: Body nur `{firstName?, lastName?, email?}` (Pydantic `extra="forbid"`, mind. ein Feld; E-Mail-Prüfung wie beim Anlegen); Keycloak-409 → 409 `"E-Mail bereits vergeben"`.
- `POST /api/admin/users/{id}/unlock` → `kc.unlock(uid)`.
- `DELETE /api/admin/users/{id}`: Body `{"confirm_username": str}`; Vergleich per `casefold()` mit dem Keycloak-Benutzernamen, sonst 422 `"Benutzername stimmt nicht ueberein"`; `ensure_not_last_admin`; danach `revoke_access` und `write_audit(..., "delete_user", ...)` mit vorher gemerktem Benutzernamen.
- Alle: `check_csrf`, `target_user` (außer Anlegen), `write_audit`.

- [ ] **Step 1: Tests** in `tests/test_admin_actions.py`:
  - `test_create_with_first_name_and_totp`: gesendet `firstName == "Inara"`, `requiredActions == ["CONFIGURE_TOTP"]`; FakeKC speichert klein → Antwort-`username == "inara"` bei Eingabe `Inara` (Review Focus 4).
  - `test_patch_profile_rejects_other_fields`: `{"firstName": "Neu", "username": "x"}` → 422; `{"firstName": "Neu"}` → gesendetes JSON enthält nur `firstName`.
  - `test_unlock_calls_brute_force_delete`.
  - `test_delete_requires_matching_username`: `"falsch"` → 422 ohne DELETE-Aufruf; `"Inara"` für `inara` → 200 mit `DELETE users/{id}` (Review Focus 4).
  - `test_delete_last_admin_rejected` → 409.
  - `test_new_actions_need_csrf`: ohne Token → 403 für PATCH, unlock, DELETE.
- [ ] **Step 2:** `.venv/bin/python -m pytest tests/test_admin_actions.py -q` → FAIL.
- [ ] **Step 3: Umsetzen.**
- [ ] **Step 4:** `.venv/bin/python -m pytest -q` → grün; `.venv/bin/ruff check app tests`.
- [ ] **Step 5: Commit** `feat(admin): Bearbeiten, Entsperren und Loeschen`; PR öffnen; nach grünen Checks und OK des Users mergen; auf INT kurz per API prüfen (Schalter dort an).

---

# Etappe 3 – Oberfläche Layout A (Branch `feat/benutzerverwaltung-ui` von `main`)

Ruling: Für Vanilla-JS gibt es keine Unit-Test-Umgebung, und die E2E-Suite läuft ohne Login (die Benutzerverwaltung ist dort unsichtbar). Verifikation daher: Template-Tests (pytest), `node --check` und die Abnahme-Checkliste in Task 10 auf INT. Der E2E-Durchlauf aus der Spec entfällt bis nach der Vorstellung (laut Spec als Erstes streichbar) — kostet, falls falsch: JS-Fehler fallen erst bei der Abnahme auf INT auf.

### Task 8: Seitengerüst, Liste, Filter und Suche

**Files:**
- Modify: `app/templates/index.html` (Bereich der Ansicht `benutzer` ersetzen; `<script src="/static/js/users.js?v={{ asset_version }}" defer></script>` nach `main.js`, nur wenn `can_manage_users`)
- Create: `app/static/js/users.js`
- Modify: `app/static/js/main.js` (alten Benutzer-Code `filterUsers`, `loadUsers`, `createUser`, `showTemporaryPassword` samt Bindings entfernen; in `showView` statt `loadUsers()` → `window.UserAdmin?.load()`)
- Modify: `app/static/css/style.css` (neuer Abschnitt „Benutzerverwaltung“)
- Test: `tests/test_users_page.py` (neu)

**Interfaces:**
- Consumes: globale Helfer aus `main.js` (`$`, `el`, `api`, `setMessage`, `adminCsrf`); API aus Etappe 2.
- Produces: `window.UserAdmin = { load(): Promise<void> }`; DOM-IDs `users-chips`, `users-search`, `users-table-body`, `users-list-message`, `user-create-open`, `user-drawer`, `user-create-form`, `temporary-password-dialog`, `temporary-password-value`, `temporary-password-copy`, `user-action-dialog`, `users-audit-list`, `users-audit-more`.
- Darstellung: Kopf „Benutzer“ + Knopf „+ Benutzer anlegen“; Chips mit Anzahl `Alle · Admins · Redaktion · Lesend · ⚠ Einrichtung offen · Gesperrt · Ohne Gruppe` (die letzten zwei nur bei > 0); Tabelle: Name (Vorname fett, sonst Benutzername; Benutzername klein darunter) · Gruppe (Abzeichen) · Status (aktiv: `--accent-soft`/`--accent-darker`; einrichtung_offen: `--warning-soft`/`--warning-line`; gesperrt: `--danger-soft`/`--danger`; deaktiviert: grau) · Zuletzt angemeldet (`heute`, `gestern`, `vor N Tagen`, ab 30 Tagen Datum, `–` bei `null`) · Knopf „⋯“ (`aria-haspopup="menu"`, `aria-label="Aktionen für <Name>"`). Eigene Zeile: Abzeichen „Du“ und Link „Mein Konto“ (`account_url`) statt „⋯“. Rollen-Erklärung als `<details>` unter dem Kopf. Keycloak-Fehler (503) → Hinweis in `users-list-message`, Tabelle leer.

- [ ] **Step 1: Tests** in `tests/test_users_page.py`: Admin (Schalter an) → `GET /` enthält alle IDs oben und `users.js`; `editor` → weder `users.js` noch `user-drawer`; kein `onclick=` im Benutzer-Bereich.
- [ ] **Step 2:** `.venv/bin/python -m pytest tests/test_users_page.py -q` → FAIL.
- [ ] **Step 3: Umsetzen** (Chips filtern, Suche über Vorname/Nachname/Benutzername/E-Mail, beide kombiniert).
- [ ] **Step 4:** `.venv/bin/python -m pytest -q` → grün; `node --check app/static/js/users.js` → keine Ausgabe.
- [ ] **Step 5: Commit** `feat(ui): Benutzerliste mit Status-Abzeichen, Filtern und Suche`.

### Task 9: Aktionen, Seitenleiste und Dialoge

**Files:**
- Modify: `app/static/js/users.js`, `app/templates/index.html`, `app/static/css/style.css`
- Test: `tests/test_users_page.py` (ergänzen)

**Interfaces:**
- „⋯“-Menü (Popover unter dem Knopf; Pfeiltasten, `Esc` schließt und gibt den Fokus zurück): Gruppe ändern · Bearbeiten · Passwort zurücksetzen · OTP zurücksetzen · Entsperren (nur `status == "gesperrt"`) · Sitzungen beenden · Deaktivieren/Aktivieren · Trenner · Löschen (rot).
- Ein `<dialog id="user-action-dialog">` für alle Rückfragen und Formulare:
  - Gruppe ändern: drei Gruppen + „Keine Gruppe (kein Zugriff)“; Herabstufen eines Admins mit zusätzlichem Hinweis.
  - Bearbeiten: Vorname, Nachname, E-Mail.
  - Passwort/OTP: „Identität von <Name> geprüft?“.
  - Deaktivieren, Sitzungen beenden: einfache Bestätigung.
  - Löschen: Feld „Zum Bestätigen Benutzernamen eintippen“; Knopf erst aktiv bei `toLocaleLowerCase`-Gleichheit.
- Seitenleiste `#user-drawer` (Vorname, Benutzername, E-Mail, Gruppe; `Esc`/„Abbrechen“ schließt; unter 720 px volle Ansicht).
- Startpasswort-Dialog: Passwort in Monospace, Knopf „Kopieren“ (`navigator.clipboard.writeText`, danach „Kopiert ✓“), Hinweis „Wird nur jetzt angezeigt – persönlich übergeben.“, ggf. `warning`; Feld beim Schließen leeren.
- Nach jeder Aktion: Erfolgsmeldung, Liste und Protokoll neu laden.

- [ ] **Step 1: Tests** ergänzen: `user-action-dialog`, `temporary-password-copy` und ein `<template id="user-menu-template">` mit den neun Menütexten wie oben.
- [ ] **Step 2:** `.venv/bin/python -m pytest tests/test_users_page.py -q` → FAIL.
- [ ] **Step 3: Umsetzen.**
- [ ] **Step 4:** `.venv/bin/python -m pytest -q` → grün; `node --check app/static/js/users.js`.
- [ ] **Step 5: Commit** `feat(ui): Aktionen-Menue, Anlegen in Seitenleiste, Startpasswort mit Kopieren`.

### Task 10: Protokoll-Anzeige, Doku, Abnahme auf INT

**Files:**
- Modify: `app/static/js/users.js`, `app/templates/index.html`
- Modify: `docs/BETRIEB.md` (Abschnitt „Benutzerverwaltung einschalten“), `.env.example` (Kommentar zu `KEYCLOAK_ADMIN_ENABLED`)
- Create: `docs/DEMO_BENUTZERVERWALTUNG.md`
- Test: `tests/test_users_page.py`

**Interfaces:**
- Protokoll unter der Tabelle: letzte 20 Einträge (`GET /api/admin/audit?limit=20`), Zeile „<TT.MM. HH:MM> · <actor_username> <Aktionstext> <target_username> <detail>“; „Weitere laden“ mit `before=<kleinste id>`, verschwindet bei < 20 neuen Einträgen. Aktionstexte: `create_user` „hat angelegt:“, `update_group` „hat Gruppe geändert:“, `update_profile` „hat bearbeitet:“, `reset_password` „hat Passwort zurückgesetzt:“, `reset_otp` „hat OTP zurückgesetzt:“, `unlock_user` „hat entsperrt:“, `logout_user` „hat Sitzungen beendet:“, `disable_user` „hat deaktiviert:“, `enable_user` „hat aktiviert:“, `delete_user` „hat gelöscht:“.

- [ ] **Step 1:** Test: `users-audit-list`, `users-audit-more` vorhanden → FAIL; umsetzen → `.venv/bin/python -m pytest -q` grün; `node --check app/static/js/users.js`.
- [ ] **Step 2: Doku.** BETRIEB.md: Secret in `.env`, Rechte prüfen mit `docker compose exec -T keycloak /opt/keycloak/bin/kcadm.sh get-roles -r hfh-pflege --uusername service-account-pflege-finder-admin --cclientid realm-management` (erwartet `view-users`, `manage-users`, `query-groups`), `KEYCLOAK_ADMIN_ENABLED=true`, `docker compose up -d app`. DEMO-Datei: anlegen → Startpasswort kopieren → privates Fenster: Erstlogin mit OTP → Gruppe ändern → deaktivieren (zweites Fenster landet beim Login) → Protokoll zeigen → Demo-Konto löschen.
- [ ] **Step 3:** Commit `feat(ui): Protokoll-Anzeige und Doku zur Benutzerverwaltung`; PR öffnen; Checks grün.
- [ ] **Step 4: Abnahme auf INT** (PR-Deploy, Schalter an); Ergebnis jeder Zeile als PR-Kommentar:
  - Liste vollständig; Status stimmt für ein Konto mit offenem OTP und eines nach 5 Fehlversuchen.
  - Anlegen → Kopieren → Erstlogin im privaten Fenster klappt.
  - Jede Menü-Aktion einmal; Fehlermeldungen verständlich.
  - Deaktivieren → zweites Fenster beim nächsten Klick beim Login.
  - Als `user-redaktion`: kein Menüpunkt „Benutzer“; `/api/admin/users` → 403.
  - 390 px Breite: Seitenleiste als volle Ansicht, kein horizontales Scrollen.
- [ ] **Step 5:** Nach OK des Users mergen; PROD-Schalter durch den User laut BETRIEB.md; Probedurchlauf Do 10.12. nach `docs/DEMO_BENUTZERVERWALTUNG.md`.
