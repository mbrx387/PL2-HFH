"""Schnelle Benutzerliste mit Status, Gruppe und letzter Anmeldung."""
from datetime import datetime
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

ENV = dict(
    AUTH_ENABLED="true",
    OIDC_ISSUER="https://example.test/idp/realms/hfh-pflege",
    OIDC_CLIENT_ID="pflege-finder",
    OIDC_CLIENT_SECRET="login-test",
    KEYCLOAK_ADMIN_ENABLED="true",
    KEYCLOAK_ADMIN_CLIENT_SECRET="admin-test",
)
GROUP_IDS = {"Lesend": "g-l", "Redaktion": "g-r", "Admins": "g-a"}


class FakeKC:
    users: list = []
    members: dict = {}
    locked: set = set()
    calls: list = []
    down = False
    lock_errors: dict = {}

    async def __aenter__(self):
        if FakeKC.down:
            raise HTTPException(503, "Keycloak-Verwaltung momentan nicht verfuegbar")
        return self

    async def __aexit__(self, *_):
        pass

    async def request(self, method, path, **kwargs):
        FakeKC.calls.append((method, path))
        if path == "users":
            return FakeKC.users
        raise AssertionError(f"unerwarteter Pfad {path}")

    async def groups(self):
        return GROUP_IDS

    async def group_members(self, group_id):
        FakeKC.calls.append(("GET", f"groups/{group_id}/members"))
        return [{"id": uid} for uid in FakeKC.members.get(group_id, [])]

    async def is_locked(self, uid):
        FakeKC.calls.append(("GET", f"attack-detection/{uid}"))
        if uid in FakeKC.lock_errors:
            raise HTTPException(FakeKC.lock_errors[uid], "Fehler")
        return uid in FakeKC.locked

    async def user_groups(self, uid):
        FakeKC.calls.append(("GET", f"users/{uid}/groups"))
        return []


@pytest.fixture
def client(make_app, monkeypatch):
    FakeKC.users, FakeKC.members, FakeKC.locked = [], {}, set()
    FakeKC.calls, FakeKC.down, FakeKC.lock_errors = [], False, {}
    app = make_app(**ENV)
    from app.auth import oauth
    from app.routers import admin

    async def login(request):
        return {"userinfo": {"sub": "actor", "sid": "session", "roles": ["admin"]}}

    monkeypatch.setattr(oauth.keycloak, "authorize_access_token", login)
    monkeypatch.setattr(admin, "verify_admin_account", AsyncMock(return_value=True))
    monkeypatch.setattr(admin, "KeycloakAdmin", FakeKC)
    with TestClient(app) as c:
        c.get("/auth/callback", follow_redirects=False)
        yield c


def _user(uid, **extra):
    return {"id": uid, "username": f"name-{uid}", "email": f"{uid}@example.test",
            "firstName": "Vor", "lastName": "Nach", "enabled": True, **extra}


def _by_id(response):
    assert response.status_code == 200
    return {u["id"]: u for u in response.json()}


def test_list_status_ranking(client):
    FakeKC.users = [
        _user("off", enabled=False), _user("lock"), _user("both", enabled=False),
        _user("setup", requiredActions=["CONFIGURE_TOTP"]), _user("ok"),
    ]
    FakeKC.locked = {"lock", "both"}
    users = _by_id(client.get("/api/admin/users"))
    assert users["off"]["status"] == "deaktiviert"
    assert users["lock"]["status"] == "gesperrt"
    assert users["both"]["status"] == "deaktiviert"
    assert users["setup"]["status"] == "einrichtung_offen"
    assert users["setup"]["setup_pending"] == ["CONFIGURE_TOTP"]
    assert users["ok"]["status"] == "aktiv"
    assert users["ok"]["setup_pending"] == []
    assert users["ok"]["enabled"] is True and users["off"]["enabled"] is False
    # Sperr-Status nur fuer aktive Konten
    checked = {p for _, p in FakeKC.calls if p.startswith("attack-detection/")}
    assert "attack-detection/off" not in checked and "attack-detection/both" not in checked


def test_list_includes_users_without_group(client):
    FakeKC.users = [_user("u1"), _user("u2")]
    FakeKC.members = {"g-l": ["u1"]}
    users = _by_id(client.get("/api/admin/users"))
    assert users["u1"]["group"] == "Lesend"
    assert users["u2"]["group"] is None
    assert users["u2"]["can_manage"] is True


def test_list_uses_constant_group_calls(client):
    FakeKC.users = [_user(f"u{i}") for i in range(20)]
    assert client.get("/api/admin/users").status_code == 200
    paths = [p for _, p in FakeKC.calls]
    assert len([p for p in paths if p.startswith("groups/") and p.endswith("/members")]) == 3
    assert not [p for p in paths if p.startswith("users/") and p.endswith("/groups")]


def test_list_marks_self_and_hides_service_accounts(client):
    FakeKC.users = [
        _user("actor"), _user("other"),
        {**_user("svc"), "username": "service-account-pflege-finder-admin",
         "serviceAccountClientId": "pflege-finder-admin"},
    ]
    users = _by_id(client.get("/api/admin/users"))
    assert set(users) == {"actor", "other"}
    assert users["actor"]["is_self"] is True and users["actor"]["can_manage"] is False
    assert users["other"]["is_self"] is False and users["other"]["can_manage"] is True


def test_list_last_login(client):
    from app.user_admin_models import record_login

    FakeKC.users = [_user("u1"), _user("u2")]
    record_login("u1")
    users = _by_id(client.get("/api/admin/users"))
    datetime.fromisoformat(users["u1"]["last_login"])
    assert users["u2"]["last_login"] is None


def test_list_503_when_keycloak_down(client):
    FakeKC.down = True
    assert client.get("/api/admin/users").status_code == 503
    assert client.get("/api/centers").status_code == 200


def test_list_survives_failing_lock_checks(client):
    FakeKC.users = [_user("gone"), _user("broken"), _user("lock")]
    FakeKC.lock_errors = {"gone": 404, "broken": 502}
    FakeKC.locked = {"lock"}
    users = _by_id(client.get("/api/admin/users"))
    assert set(users) == {"gone", "broken", "lock"}
    assert users["gone"]["status"] == "aktiv"
    assert users["broken"]["status"] == "aktiv"
    assert users["lock"]["status"] == "gesperrt"


def test_list_user_in_two_groups_shows_highest_group(client):
    # Wirksame App-Rolle: Admins > Redaktion > Lesend.
    FakeKC.users = [_user("u1"), _user("u2")]
    FakeKC.members = {"g-l": ["u1", "u2"], "g-r": ["u2"], "g-a": ["u1"]}
    rows = _by_id(client.get("/api/admin/users"))
    assert rows["u1"]["group"] == "Admins"
    assert rows["u2"]["group"] == "Redaktion"
