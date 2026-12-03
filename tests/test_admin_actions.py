"""Neue Aktionen der Benutzerverwaltung: anlegen mit Vorname, bearbeiten, entsperren, loeschen."""
import re
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

ACTOR = "aaaaaaaa-1234-1234-1234-123456789abc"
ADMIN2 = "bbbbbbbb-1234-1234-1234-123456789abc"
INARA = "cccccccc-1234-1234-1234-123456789abc"
NEWID = "eeeeeeee-1234-1234-1234-123456789abc"


@pytest.fixture
def actions_client(make_app, monkeypatch):
    """Admin-Sitzung (ACTOR) mit gefaktem Keycloak; liefert (client, headers, state)."""
    app = make_app(
        AUTH_ENABLED="true", OIDC_ISSUER="https://example.test/idp/realms/hfh-pflege",
        OIDC_CLIENT_ID="pflege-finder", OIDC_CLIENT_SECRET="login-test",
        KEYCLOAK_ADMIN_ENABLED="true", KEYCLOAK_ADMIN_CLIENT_SECRET="admin-test",
    )
    from app.auth import oauth
    from app.routers import admin

    async def login(request):
        return {"userinfo": {"sub": ACTOR, "sid": "s", "roles": ["admin"],
                             "preferred_username": "actor"}}

    monkeypatch.setattr(oauth.keycloak, "authorize_access_token", login)
    monkeypatch.setattr(admin, "verify_admin_account", AsyncMock(return_value=True))
    state = {
        "users": {
            ACTOR: {"username": "actor", "enabled": True, "groups": ["Admins"]},
            ADMIN2: {"username": "admin2", "enabled": True, "groups": ["Admins"]},
            INARA: {"username": "inara", "enabled": True, "groups": ["Lesend"]},
        },
        "calls": [],
        "bodies": [],
        "conflict_on_put": False,
    }

    class FakeKC:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def request(self, method, path, **kwargs):
            state["calls"].append((method, path))
            if "json" in kwargs:
                state["bodies"].append((method, path, kwargs["json"]))
            if method == "POST" and path == "users":
                # Keycloak speichert Benutzernamen klein.
                body = kwargs["json"]
                state["users"][NEWID] = {"username": body["username"].lower(),
                                         "enabled": False, "groups": []}
                return None
            if method == "GET" and path == "users":
                name = kwargs["params"]["username"].lower()
                return [{"id": uid, **u} for uid, u in state["users"].items()
                        if u["username"] == name]
            m = re.fullmatch(r"users/([^/]+)", path)
            if m and method == "GET":
                user = state["users"].get(m.group(1))
                return {"id": m.group(1), **user} if user else None
            if m and method == "PUT" and state["conflict_on_put"]:
                raise HTTPException(409, "Benutzername oder E-Mail bereits vergeben")
            if m and method == "PUT" and "enabled" in kwargs["json"]:
                state["users"][m.group(1)]["enabled"] = kwargs["json"]["enabled"]
            return None

        async def user_groups(self, uid):
            return [{"name": g} for g in state["users"][uid]["groups"]]

        async def groups(self):
            return {"Lesend": "g-l", "Redaktion": "g-r", "Admins": "g-a"}

        async def group_members(self, group_id):
            name = {"g-l": "Lesend", "g-r": "Redaktion", "g-a": "Admins"}[group_id]
            return [{"id": uid, "enabled": u["enabled"]}
                    for uid, u in state["users"].items() if name in u["groups"]]

        async def set_group(self, uid, group):
            state["users"][uid]["groups"] = [group] if group else []

        async def unlock(self, uid):
            state["calls"].append(("UNLOCK", uid))

    monkeypatch.setattr(admin, "KeycloakAdmin", FakeKC)
    with TestClient(app) as client:
        client.get("/auth/callback", follow_redirects=False)
        token = re.search(r'data-admin-csrf="([^"]*)"', client.get("/").text).group(1)
        yield client, {"X-CSRF-Token": token}, state


def test_create_with_first_name_and_totp(actions_client):
    client, headers, state = actions_client
    response = client.post("/api/admin/users", headers=headers, json={
        "username": "Newbie", "email": "n@example.org", "group": "Lesend",
        "firstName": "Inara", "lastName": "Test"})
    assert response.status_code == 201
    sent = next(b for m, p, b in state["bodies"] if (m, p) == ("POST", "users"))
    assert sent["firstName"] == "Inara"
    assert sent["lastName"] == "Test"
    assert "CONFIGURE_TOTP" in sent["requiredActions"]
    # Keycloak speichert klein: die Antwort nennt den gespeicherten Namen.
    assert response.json()["username"] == "newbie"
    assert response.json()["id"] == NEWID
    assert response.json()["temporary_password"]


def test_create_without_names_omits_them(actions_client):
    client, headers, state = actions_client
    response = client.post("/api/admin/users", headers=headers, json={
        "username": "Plain", "email": "p@example.org", "group": "Lesend"})
    assert response.status_code == 201
    sent = next(b for m, p, b in state["bodies"] if (m, p) == ("POST", "users"))
    assert "firstName" not in sent and "lastName" not in sent


def test_patch_profile_rejects_other_fields(actions_client):
    client, headers, state = actions_client
    url = f"/api/admin/users/{INARA}"
    assert client.patch(url, headers=headers,
                        json={"firstName": "Neu", "username": "x"}).status_code == 422
    assert client.patch(url, headers=headers, json={}).status_code == 422
    assert not [c for c in state["calls"] if c[0] == "PUT"]
    response = client.patch(url, headers=headers, json={"firstName": "Neu"})
    assert response.status_code == 200
    put = [b for m, p, b in state["bodies"] if (m, p) == ("PUT", f"users/{INARA}")]
    assert put == [{"firstName": "Neu"}]


def test_patch_profile_validates_email_and_conflict(actions_client):
    client, headers, state = actions_client
    url = f"/api/admin/users/{INARA}"
    assert client.patch(url, headers=headers, json={"email": "kaputt"}).status_code == 422
    state["conflict_on_put"] = True
    response = client.patch(url, headers=headers, json={"email": "a@example.org"})
    assert response.status_code == 409
    assert response.json()["detail"] == "E-Mail bereits vergeben"


def test_unlock_calls_brute_force_delete(actions_client):
    client, headers, state = actions_client
    response = client.post(f"/api/admin/users/{INARA}/unlock", headers=headers)
    assert response.status_code == 200
    assert ("UNLOCK", INARA) in state["calls"]


def test_delete_requires_matching_username(actions_client):
    client, headers, state = actions_client
    url = f"/api/admin/users/{INARA}"
    response = client.request("DELETE", url, headers=headers, json={"confirm_username": "falsch"})
    assert response.status_code == 422
    assert response.json()["detail"] == "Benutzername stimmt nicht ueberein"
    assert ("DELETE", f"users/{INARA}") not in state["calls"]
    response = client.request("DELETE", url, headers=headers, json={"confirm_username": "Inara"})
    assert response.status_code == 200
    assert ("DELETE", f"users/{INARA}") in state["calls"]


def test_delete_last_admin_rejected(actions_client):
    client, headers, state = actions_client
    state["users"][ACTOR]["enabled"] = False
    response = client.request("DELETE", f"/api/admin/users/{ADMIN2}", headers=headers,
                              json={"confirm_username": "admin2"})
    assert response.status_code == 409
    assert ("DELETE", f"users/{ADMIN2}") not in state["calls"]


def test_delete_revokes_access(actions_client):
    from datetime import UTC, datetime, timedelta

    from app.user_admin_models import access_revoked_since

    client, headers, _ = actions_client
    before = datetime.now(UTC) - timedelta(seconds=5)
    client.request("DELETE", f"/api/admin/users/{INARA}", headers=headers,
                   json={"confirm_username": "inara"})
    assert access_revoked_since(INARA, before) is True


def test_delete_revokes_before_keycloak_delete(actions_client, monkeypatch):
    from datetime import UTC, datetime, timedelta

    from app.routers import admin
    from app.user_admin_models import access_revoked_since

    client, headers, _ = actions_client
    real_kc = admin.KeycloakAdmin

    class FailingDelete(real_kc):
        async def request(self, method, path, **kwargs):
            if method == "DELETE":
                raise HTTPException(502, "Keycloak-Fehler")
            return await super().request(method, path, **kwargs)

    monkeypatch.setattr(admin, "KeycloakAdmin", FailingDelete)
    before = datetime.now(UTC) - timedelta(seconds=5)
    response = client.request("DELETE", f"/api/admin/users/{INARA}", headers=headers,
                              json={"confirm_username": "inara"})
    assert response.status_code == 502
    assert access_revoked_since(INARA, before) is True


def test_new_actions_need_csrf(actions_client):
    client, _, state = actions_client
    base = f"/api/admin/users/{INARA}"
    assert client.patch(base, json={"firstName": "x"}).status_code == 403
    assert client.post(f"{base}/unlock").status_code == 403
    assert client.request("DELETE", base, json={"confirm_username": "inara"}).status_code == 403
    assert not [c for c in state["calls"] if c[0] not in ("GET",)]
