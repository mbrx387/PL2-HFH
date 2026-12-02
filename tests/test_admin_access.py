import asyncio
from unittest.mock import AsyncMock

from fastapi import HTTPException
from fastapi.testclient import TestClient

UID = "12345678-1234-1234-1234-123456789abc"


def _admin_app(make_app, monkeypatch):
    app = make_app(
        AUTH_ENABLED="true", OIDC_ISSUER="https://example.test/idp/realms/hfh-pflege",
        OIDC_CLIENT_ID="pflege-finder", OIDC_CLIENT_SECRET="login-test",
        KEYCLOAK_ADMIN_ENABLED="true", KEYCLOAK_ADMIN_CLIENT_SECRET="admin-test",
    )
    from app.auth import oauth

    async def login(request):
        return {"userinfo": {"sub": "actor", "sid": "session", "roles": ["admin"]}}

    monkeypatch.setattr(oauth.keycloak, "authorize_access_token", login)
    return app


def _client(app):
    client = TestClient(app)
    assert client.get("/auth/callback", follow_redirects=False).status_code == 307
    return client


def test_pages_do_not_call_keycloak_when_admin_enabled(make_app, monkeypatch):
    app = _admin_app(make_app, monkeypatch)
    from app.keycloak_admin import KeycloakAdmin

    async def forbidden(self):
        raise AssertionError("Keycloak darf hier nicht aufgerufen werden")

    monkeypatch.setattr(KeycloakAdmin, "__aenter__", forbidden)
    with _client(app) as client:
        assert client.get("/").status_code == 200
        assert client.get("/api/centers").status_code == 200


def test_admin_api_rejects_account_no_longer_admin(make_app, monkeypatch):
    app = _admin_app(make_app, monkeypatch)
    from app.routers import admin

    monkeypatch.setattr(admin, "verify_admin_account", AsyncMock(return_value=False))
    with _client(app) as client:
        response = client.get("/api/admin/users")
        assert response.status_code == 403
        assert "neu anmelden" in response.json()["detail"]


def test_admin_api_503_when_keycloak_down(make_app, monkeypatch):
    app = _admin_app(make_app, monkeypatch)
    from app.routers import admin

    monkeypatch.setattr(
        admin, "verify_admin_account", AsyncMock(side_effect=HTTPException(503, "down"))
    )
    with _client(app) as client:
        assert client.get("/api/admin/users").status_code == 503
        assert client.get("/").status_code == 200


def _fake_kc(account, groups, paths=None):
    class FakeKC:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def request(self, method, path, **kwargs):
            if paths is not None:
                paths.append(path)
            if "/sessions" in path:
                raise AssertionError("Sitzungen duerfen nicht abgefragt werden")
            if isinstance(account, Exception):
                raise account
            return account

        async def user_groups(self, uid):
            return groups

    return FakeKC


def test_verify_admin_account_checks_enabled_and_group(monkeypatch):
    from app.routers import admin

    admins = [{"name": "Admins"}]
    cases = [
        (_fake_kc({"enabled": False}, admins), False),
        (_fake_kc({"enabled": True}, [{"name": "Lesend"}]), False),
        (_fake_kc({"enabled": True}, admins), True),
        (_fake_kc(HTTPException(404, "weg"), admins), False),
    ]
    for fake, expected in cases:
        monkeypatch.setattr(admin, "KeycloakAdmin", fake)
        assert asyncio.run(admin.verify_admin_account(UID)) is expected


def test_verify_admin_account_never_reads_sessions(monkeypatch):
    from app.routers import admin

    paths = []
    monkeypatch.setattr(
        admin, "KeycloakAdmin", _fake_kc({"enabled": True}, [{"name": "Admins"}], paths)
    )
    assert asyncio.run(admin.verify_admin_account(UID)) is True
    assert paths and not any("/sessions" in p for p in paths)
