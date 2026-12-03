"""Protokoll der Benutzerverwaltung und letzte Anmeldung (App-Datenbank)."""
import re
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

ENV = dict(
    AUTH_ENABLED="true",
    OIDC_ISSUER="https://example.test/idp/realms/hfh-pflege",
    OIDC_CLIENT_ID="pflege-finder",
    OIDC_CLIENT_SECRET="login-test",
    KEYCLOAK_ADMIN_ENABLED="true",
    KEYCLOAK_ADMIN_CLIENT_SECRET="admin-test",
)
UID = "12345678-1234-1234-1234-123456789abc"


class FakeKC:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        pass

    async def request(self, method, path, **kwargs):
        if method == "GET":
            return {"username": "student", "email": "student@example.test", "enabled": True}
        return None

    async def user_groups(self, uid):
        return [{"name": "Lesend"}]


def _setup(make_app, monkeypatch, role="admin"):
    app = make_app(**ENV)
    from app.auth import oauth
    from app.routers import admin

    async def login(request):
        return {"userinfo": {"sub": "actor", "preferred_username": "adminuser",
                             "sid": "session", "roles": [role]}}

    monkeypatch.setattr(oauth.keycloak, "authorize_access_token", login)
    monkeypatch.setattr(admin, "verify_admin_account", AsyncMock(return_value=True))
    monkeypatch.setattr(admin, "KeycloakAdmin", FakeKC)
    return app


def _login(client):
    client.get("/auth/callback", follow_redirects=False)
    page = client.get("/")
    return re.search(r'data-admin-csrf="([^"]*)"', page.text).group(1)


def test_login_records_last_login(make_app, monkeypatch):
    app = _setup(make_app, monkeypatch)
    from app.user_admin_models import last_logins

    with TestClient(app) as client:
        client.get("/auth/callback", follow_redirects=False)
        seen = last_logins(["actor", "other"])
    assert set(seen) == {"actor"}
    assert datetime.now(UTC) - seen["actor"] < timedelta(minutes=1)


def test_action_writes_audit_without_password(make_app, monkeypatch):
    app = _setup(make_app, monkeypatch)
    with TestClient(app) as client:
        token = _login(client)
        response = client.post(f"/api/admin/users/{UID}/reset-password", headers={"X-CSRF-Token": token})
        assert response.status_code == 200
        password = response.json()["temporary_password"]
        entries = client.get("/api/admin/audit").json()
    assert len(entries) == 1
    entry = entries[0]
    assert entry["action"] == "reset_password"
    assert entry["actor_username"] == "adminuser"
    assert entry["target_username"] == "student"
    assert all(password not in str(value) for value in entry.values())


def test_audit_failure_does_not_fail_action(make_app, monkeypatch):
    app = _setup(make_app, monkeypatch)
    import app.user_admin_models as models

    def kaputt(*args, **kwargs):
        raise RuntimeError("DB nicht erreichbar")

    with TestClient(app) as client:
        token = _login(client)
        monkeypatch.setattr(models, "UserAdminAudit", kaputt)
        response = client.post(f"/api/admin/users/{UID}/logout", headers={"X-CSRF-Token": token})
    assert response.status_code == 200


def test_audit_paging(make_app, monkeypatch):
    app = _setup(make_app, monkeypatch)
    from app.user_admin_models import write_audit

    actor = {"sub": "actor", "preferred_username": "adminuser"}
    with TestClient(app) as client:
        _login(client)
        for name in ("a", "b", "c"):
            write_audit(actor, "logout_user", UID, name)
        first = client.get("/api/admin/audit?limit=2").json()
        assert [e["target_username"] for e in first] == ["c", "b"]
        second = client.get(f"/api/admin/audit?limit=2&before={first[-1]['id']}").json()
        assert [e["target_username"] for e in second] == ["a"]
        assert client.get("/api/admin/audit?limit=0").status_code == 422
        assert client.get("/api/admin/audit?limit=101").status_code == 422
        assert client.get("/api/admin/audit?before=0").status_code == 422
        assert client.get(f"/api/admin/audit?before={2**63}").status_code == 422


def test_audit_requires_admin(make_app, monkeypatch):
    app = _setup(make_app, monkeypatch, role="editor")
    with TestClient(app) as client:
        client.get("/auth/callback", follow_redirects=False)
        assert client.get("/api/admin/audit").status_code == 403
