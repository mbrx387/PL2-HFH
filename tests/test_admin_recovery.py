# ANFANG NEU ISSUE #60
import re
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize("enabled", [False, True])
def test_admin_switch(make_app, monkeypatch, enabled):
    app = make_app(
        AUTH_ENABLED="true", OIDC_ISSUER="https://example.test/idp/realms/hfh-pflege",
        OIDC_CLIENT_ID="pflege-finder", OIDC_CLIENT_SECRET="login-test",
        KEYCLOAK_ADMIN_ENABLED=str(enabled).lower(),
        KEYCLOAK_ADMIN_CLIENT_SECRET="admin-test" if enabled else "",
    )
    from app.auth import oauth

    async def login(request):
        info = {"sub": "actor", "roles": ["admin"]}
        if enabled:
            info["sid"] = "session"
        return {"userinfo": info}

    validate = AsyncMock(return_value=True)
    monkeypatch.setattr(oauth.keycloak, "authorize_access_token", login)
    monkeypatch.setattr("app.auth.validate_keycloak_session", validate)
    with TestClient(app) as client:
        assert client.get("/auth/callback", follow_redirects=False).status_code == 307
        page = client.get("/")
        assert page.status_code == 200
        assert ('data-can-manage-users="true"' in page.text) is enabled
        assert ("/api/admin/users" in app.openapi()["paths"]) is enabled
        assert bool(validate.await_count) is enabled
        if not enabled:
            assert client.get("/api/admin/users").status_code == 404
# ENDE NEU ISSUE #60

# ANFANG NEU ISSUE #53
@pytest.mark.parametrize("role,csrf,group,expected", [
    ("admin", True, "Lesend", 200),
    ("reader", True, "Lesend", 403),
    ("editor", True, "Lesend", 403),
    ("admin", False, "Lesend", 403),
    ("admin", True, "Admins", 409),
])
def test_password_reset(make_app, monkeypatch, role, csrf, group, expected):
    app = make_app(
        AUTH_ENABLED="true", OIDC_ISSUER="https://example.test/idp/realms/hfh-pflege",
        OIDC_CLIENT_ID="pflege-finder", OIDC_CLIENT_SECRET="login-test",
        KEYCLOAK_ADMIN_ENABLED="true", KEYCLOAK_ADMIN_CLIENT_SECRET="admin-test",
    )
    from app.auth import oauth
    from app.routers import admin

    async def login(request):
        return {"userinfo": {"sub": "actor", "sid": "session", "roles": [role]}}

    monkeypatch.setattr(oauth.keycloak, "authorize_access_token", login)
    monkeypatch.setattr("app.auth.validate_keycloak_session", AsyncMock(return_value=True))
    calls = []

    class FakeKC:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def request(self, method, path, **kwargs):
            calls.append((method, path, kwargs))
            if method == "GET":
                return {"username": "student", "email": "student@example.test", "enabled": True}
            return None

        async def user_groups(self, uid):
            return [{"name": group}]

    monkeypatch.setattr(admin, "KeycloakAdmin", FakeKC)
    uid = "12345678-1234-1234-1234-123456789abc"
    with TestClient(app) as client:
        client.get("/auth/callback", follow_redirects=False)
        page = client.get("/")
        token = re.search(r'data-admin-csrf="([^"]*)"', page.text).group(1)
        response = client.post(
            f"/api/admin/users/{uid}/reset-password",
            headers={"X-CSRF-Token": token if csrf else "invalid"},
        )
        assert response.status_code == expected
        writes = [c for c in calls if c[0] != "GET"]
        if expected == 200:
            password = response.json()["temporary_password"]
            assert len(password) >= 32
            assert response.headers["cache-control"] == "no-store"
            assert writes == [
                ("PUT", f"users/{uid}/reset-password", {"json": {
                    "type": "password", "value": password, "temporary": True,
                }}),
                ("POST", f"users/{uid}/logout", {}),
            ]
        else:
            assert not writes
            assert "temporary_password" not in response.json()
# ENDE NEU ISSUE #53
