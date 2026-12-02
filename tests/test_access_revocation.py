"""Sofortiger Rechte-Widerruf ueber die App-Datenbank (Tabelle user_access_revocation)."""
import re
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

ENV = dict(
    AUTH_ENABLED="true",
    OIDC_ISSUER="https://example.test/idp/realms/hfh-pflege",
    OIDC_CLIENT_ID="pflege-finder",
    OIDC_CLIENT_SECRET="login-test",
)


def _login_stub(monkeypatch, roles=("reader",), sid=None):
    from app.auth import oauth

    async def login(request):
        info = {"sub": "actor", "roles": list(roles)}
        if sid:
            info["sid"] = sid
        return {"userinfo": info}

    monkeypatch.setattr(oauth.keycloak, "authorize_access_token", login)


def test_revocation_after_login_redirects_page(make_app, monkeypatch):
    app = make_app(**ENV)
    _login_stub(monkeypatch)
    from app.user_admin_models import revoke_access

    with TestClient(app) as client:
        client.get("/auth/callback", follow_redirects=False)
        assert client.get("/").status_code == 200
        revoke_access("actor")
        first = client.get("/", follow_redirects=False)
        assert first.status_code == 307
        assert first.headers["location"] == "/auth/login?next=%2F"
        # Sitzung wurde geleert: auch der naechste Aufruf leitet um.
        second = client.get("/", follow_redirects=False)
        assert second.status_code == 307
        assert second.headers["location"] == "/auth/login?next=%2F"


def test_revocation_after_login_api_401(make_app, monkeypatch):
    app = make_app(**ENV)
    _login_stub(monkeypatch)
    from app.user_admin_models import revoke_access

    with TestClient(app) as client:
        client.get("/auth/callback", follow_redirects=False)
        assert client.get("/api/centers").status_code == 200
        revoke_access("actor")
        response = client.get("/api/centers")
        assert response.status_code == 401
        assert response.json()["detail"] == "Bitte neu anmelden"


def test_revocation_before_login_has_no_effect(make_app, monkeypatch):
    app = make_app(**ENV)
    _login_stub(monkeypatch)
    from app.user_admin_models import revoke_access

    with TestClient(app) as client:
        revoke_access("actor")
        client.get("/auth/callback", follow_redirects=False)
        assert client.get("/").status_code == 200


def test_session_without_login_at_forces_relogin(make_app, monkeypatch):
    app = make_app(**ENV)
    _login_stub(monkeypatch)
    from app import auth

    monkeypatch.setattr(auth, "login_timestamp", lambda: "")
    with TestClient(app) as client:
        client.get("/auth/callback", follow_redirects=False)
        response = client.get("/", follow_redirects=False)
        assert response.status_code == 307
        assert response.headers["location"] == "/auth/login?next=%2F"


def test_access_revoked_since_handles_naive_sqlite_values(make_app):
    make_app()
    from app.user_admin_models import access_revoked_since, revoke_access

    before = datetime.now(UTC) - timedelta(seconds=5)
    assert access_revoked_since("nobody", before) is False
    revoke_access("someone")
    revoke_access("someone")  # Upsert, kein Fehler
    assert access_revoked_since("someone", before) is True
    assert access_revoked_since("someone", datetime.now(UTC) + timedelta(seconds=5)) is False


def test_admin_actions_revoke_target(make_app, monkeypatch):
    app = make_app(
        **ENV, KEYCLOAK_ADMIN_ENABLED="true", KEYCLOAK_ADMIN_CLIENT_SECRET="admin-test"
    )
    _login_stub(monkeypatch, roles=("admin",), sid="session")
    from app.routers import admin
    from app.user_admin_models import access_revoked_since

    monkeypatch.setattr(admin, "verify_admin_account", AsyncMock(return_value=True))

    class FakeKC:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def request(self, method, path, **kwargs):
            if method == "GET" and path.endswith("/credentials"):
                return []
            if method == "GET":
                return {"username": "student", "email": "s@example.test", "enabled": True}
            return None

        async def user_groups(self, uid):
            return [{"name": "Lesend"}]

        async def set_group(self, uid, group):
            return None

    monkeypatch.setattr(admin, "KeycloakAdmin", FakeKC)
    uid = "12345678-1234-1234-1234-123456789abc"
    with TestClient(app) as client:
        client.get("/auth/callback", follow_redirects=False)
        page = client.get("/")
        token = re.search(r'data-admin-csrf="([^"]*)"', page.text).group(1)
        headers = {"X-CSRF-Token": token}
        actions = [
            ("PUT", f"/api/admin/users/{uid}/enabled", {"enabled": False}),
            ("PUT", f"/api/admin/users/{uid}/group", {"group": "Lesend"}),
            ("POST", f"/api/admin/users/{uid}/logout", None),
            ("POST", f"/api/admin/users/{uid}/reset-otp", None),
            ("POST", f"/api/admin/users/{uid}/reset-password", None),
        ]
        for method, url, body in actions:
            before = datetime.now(UTC)
            response = client.request(method, url, json=body, headers=headers)
            assert response.status_code == 200, (url, response.text)
            assert access_revoked_since(uid, before), url
            assert not access_revoked_since("actor", before), url


def test_revocation_survives_failing_keycloak_logout(make_app, monkeypatch):
    app = make_app(
        **ENV, KEYCLOAK_ADMIN_ENABLED="true", KEYCLOAK_ADMIN_CLIENT_SECRET="admin-test"
    )
    _login_stub(monkeypatch, roles=("admin",), sid="session")
    from fastapi import HTTPException

    from app.routers import admin
    from app.user_admin_models import access_revoked_since

    monkeypatch.setattr(admin, "verify_admin_account", AsyncMock(return_value=True))

    class FakeKC:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def request(self, method, path, **kwargs):
            if method == "POST" and path.endswith("/logout"):
                raise HTTPException(502, "Keycloak nicht erreichbar")
            if method == "GET" and path.endswith("/credentials"):
                return []
            if method == "GET":
                return {"username": "student", "email": "s@example.test", "enabled": True}
            return None

        async def user_groups(self, uid):
            return [{"name": "Lesend"}]

        async def set_group(self, uid, group):
            return None

    monkeypatch.setattr(admin, "KeycloakAdmin", FakeKC)
    uid = "12345678-1234-1234-1234-123456789abc"
    with TestClient(app) as client:
        client.get("/auth/callback", follow_redirects=False)
        token = re.search(r'data-admin-csrf="([^"]*)"', client.get("/").text).group(1)
        headers = {"X-CSRF-Token": token}
        actions = [
            ("PUT", f"/api/admin/users/{uid}/enabled", {"enabled": False}),
            ("PUT", f"/api/admin/users/{uid}/group", {"group": "Lesend"}),
            ("POST", f"/api/admin/users/{uid}/logout", None),
            ("POST", f"/api/admin/users/{uid}/reset-otp", None),
        ]
        for method, url, body in actions:
            before = datetime.now(UTC)
            response = client.request(method, url, json=body, headers=headers)
            assert response.status_code >= 500, (url, response.status_code)
            assert access_revoked_since(uid, before), url
