import re
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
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
    from app.routers import admin

    async def login(request):
        info = {"sub": "actor", "roles": ["admin"]}
        if enabled:
            info["sid"] = "session"
        return {"userinfo": info}

    monkeypatch.setattr(oauth.keycloak, "authorize_access_token", login)
    monkeypatch.setattr(admin, "verify_admin_account", AsyncMock(return_value=True))
    with TestClient(app) as client:
        assert client.get("/auth/callback", follow_redirects=False).status_code == 307
        page = client.get("/")
        assert page.status_code == 200
        assert ('data-can-manage-users="true"' in page.text) is enabled
        assert ("/api/admin/users" in app.openapi()["paths"]) is enabled
        if not enabled:
            assert client.get("/api/admin/users").status_code == 404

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
    monkeypatch.setattr(admin, "verify_admin_account", AsyncMock(return_value=True))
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


UID = "12345678-1234-1234-1234-123456789abc"
SERVICE_UID = "99999999-1234-1234-1234-123456789abc"


@pytest.fixture
def admin_client(make_app, monkeypatch):
    """Angemeldeter Admin mit gefaktem Keycloak; liefert (client, token, calls, fake)."""
    app = make_app(
        AUTH_ENABLED="true", OIDC_ISSUER="https://example.test/idp/realms/hfh-pflege",
        OIDC_CLIENT_ID="pflege-finder", OIDC_CLIENT_SECRET="login-test",
        KEYCLOAK_ADMIN_ENABLED="true", KEYCLOAK_ADMIN_CLIENT_SECRET="admin-test",
    )
    from app.auth import oauth
    from app.routers import admin

    async def login(request):
        return {"userinfo": {"sub": "actor", "sid": "session", "roles": ["admin"]}}

    monkeypatch.setattr(oauth.keycloak, "authorize_access_token", login)
    monkeypatch.setattr(admin, "verify_admin_account", AsyncMock(return_value=True))
    calls = []
    fail_logout = {"on": False}

    class FakeKC:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def request(self, method, path, **kwargs):
            calls.append((method, path, kwargs))
            if method == "POST" and path.endswith("/logout") and fail_logout["on"]:
                raise HTTPException(503, "Keycloak nicht erreichbar")
            if method == "GET" and path == "users":
                if kwargs.get("params", {}).get("username"):
                    return [{"id": UID}]
                return [
                    {"id": UID, "username": "student", "email": "s@example.test", "enabled": True},
                    {"id": SERVICE_UID, "username": "service-account-pflege-finder-admin",
                     "enabled": True},
                ]
            if method == "GET" and path == f"users/{SERVICE_UID}":
                return {"id": SERVICE_UID, "username": "service-account-pflege-finder-admin",
                        "enabled": True}
            if method == "GET":
                return {"username": "student", "email": "student@example.test", "enabled": True}
            return None

        async def user_groups(self, uid):
            return [{"name": "Lesend"}]

        async def groups(self):
            return {"Lesend": "g-l", "Redaktion": "g-r", "Admins": "g-a"}

        async def group_members(self, group_id):
            return [{"id": UID}] if group_id == "g-l" else []

        async def is_locked(self, uid):
            return False

        async def set_group(self, uid, group):
            calls.append(("GROUP", uid, group))

    monkeypatch.setattr(admin, "KeycloakAdmin", FakeKC)
    with TestClient(app) as client:
        client.get("/auth/callback", follow_redirects=False)
        page = client.get("/")
        token = re.search(r'data-admin-csrf="([^"]*)"', page.text).group(1)
        yield client, {"X-CSRF-Token": token}, calls, fail_logout


def test_create_user_returns_generated_password(admin_client):
    client, headers, calls, _ = admin_client
    response = client.post("/api/admin/users", headers=headers, json={
        "username": "neuer.nutzer", "email": "neu@example.test", "group": "Lesend",
    })
    assert response.status_code == 201
    password = response.json()["temporary_password"]
    assert len(password) >= 32
    assert response.headers["cache-control"] == "no-store"
    create = next(c for c in calls if c[0] == "POST" and c[1] == "users")
    credential = create[2]["json"]["credentials"][0]
    assert credential["value"] == password
    assert credential["temporary"] is True


def test_service_account_is_hidden_and_protected(admin_client):
    client, headers, calls, _ = admin_client
    names = [u["username"] for u in client.get("/api/admin/users").json()]
    assert names == ["student"]
    response = client.post(f"/api/admin/users/{SERVICE_UID}/logout", headers=headers)
    assert response.status_code == 403
    assert not [c for c in calls if c[0] == "POST" and c[1].endswith("/logout")]


def test_reset_password_logout_failure_still_returns_password(admin_client):
    client, headers, calls, fail_logout = admin_client
    fail_logout["on"] = True
    response = client.post(f"/api/admin/users/{UID}/reset-password", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert len(body["temporary_password"]) >= 32
    assert body["warning"] == "Sitzungen konnten nicht beendet werden"
    assert response.headers["cache-control"] == "no-store"


def test_no_issue_markers_left():
    # Suchtexte werden zusammengesetzt, damit dieser Test sich nicht selbst findet.
    markers = [a + " " + b for a in ("ANFANG", "ENDE") for b in ("NEU", "GE")]
    root = Path(__file__).resolve().parent.parent
    files = [
        ".env.example", "app/auth.py", "app/config.py", "app/main.py",
        "app/routers/admin.py", "app/static/js/main.js", "app/templates/index.html",
        "tests/conftest.py", "tests/test_admin_recovery.py",
    ]
    found = [
        f"{name}: {marker}"
        for name in files
        for marker in markers
        if marker in (root / name).read_text(encoding="utf-8")
    ]
    assert not found


def test_callback_works_without_session_id(make_app, monkeypatch):
    # Die Keycloak-Sitzungs-ID wird nicht mehr gebraucht; fehlt sie, darf der Login nicht scheitern.
    app = make_app(
        AUTH_ENABLED="true", OIDC_ISSUER="https://example.test/idp/realms/hfh-pflege",
        OIDC_CLIENT_ID="pflege-finder", OIDC_CLIENT_SECRET="login-test",
        KEYCLOAK_ADMIN_ENABLED="true", KEYCLOAK_ADMIN_CLIENT_SECRET="admin-test",
    )
    from app.auth import oauth

    async def login(request):
        return {"userinfo": {"sub": "actor", "roles": ["admin"]}}

    monkeypatch.setattr(oauth.keycloak, "authorize_access_token", login)
    with TestClient(app) as client:
        assert client.get("/auth/callback", follow_redirects=False).status_code == 307


def test_env_example_keeps_admin_api_off():
    root = Path(__file__).resolve().parent.parent
    text = (root / ".env.example").read_text(encoding="utf-8")
    assert re.search(r"^KEYCLOAK_ADMIN_ENABLED=false\s*$", text, re.M)
