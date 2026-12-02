"""Regeln der Benutzerverwaltung: Admins verwalten Admins, Schutz des letzten Admins."""
import re
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

ACTOR = "aaaaaaaa-1234-1234-1234-123456789abc"
ADMIN2 = "bbbbbbbb-1234-1234-1234-123456789abc"
STUDENT = "cccccccc-1234-1234-1234-123456789abc"
NOGROUP = "dddddddd-1234-1234-1234-123456789abc"
ALL_ACTIONS = [
    ("PUT", "enabled", {"enabled": False}),
    ("PUT", "group", {"group": "Lesend"}),
    ("POST", "logout", None),
    ("POST", "reset-otp", None),
    ("POST", "reset-password", None),
]


@pytest.fixture
def rules_client(make_app, monkeypatch):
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
            STUDENT: {"username": "student", "enabled": True, "groups": ["Lesend"]},
            NOGROUP: {"username": "nogroup", "enabled": False, "groups": []},
        },
        "calls": [],
        "fail_logout": False,
    }

    class FakeKC:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def request(self, method, path, **kwargs):
            state["calls"].append((method, path))
            if method == "POST" and path.endswith("/logout") and state["fail_logout"]:
                raise HTTPException(503, "Keycloak nicht erreichbar")
            m = re.fullmatch(r"users/([^/]+)", path)
            if m and method == "GET":
                user = state["users"].get(m.group(1))
                return {"id": m.group(1), **user} if user else None
            if m and method == "PUT" and "enabled" in kwargs.get("json", {}):
                state["users"][m.group(1)]["enabled"] = kwargs["json"]["enabled"]
            if path.endswith("/credentials"):
                return []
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

    monkeypatch.setattr(admin, "KeycloakAdmin", FakeKC)
    with TestClient(app) as client:
        client.get("/auth/callback", follow_redirects=False)
        token = re.search(r'data-admin-csrf="([^"]*)"', client.get("/").text).group(1)
        yield client, {"X-CSRF-Token": token}, state


def _call(client, headers, uid, method, action, body):
    return client.request(method, f"/api/admin/users/{uid}/{action}", headers=headers, json=body)


@pytest.mark.parametrize("method,action,body", ALL_ACTIONS)
def test_actions_on_self_rejected(rules_client, method, action, body):
    client, headers, state = rules_client
    response = _call(client, headers, ACTOR, method, action, body)
    assert response.status_code == 409
    assert response.json()["detail"] == "Eigenes Konto ueber Mein Konto verwalten"
    assert not [c for c in state["calls"] if c[0] != "GET"]


def test_admin_can_manage_other_admin(rules_client):
    client, headers, state = rules_client
    assert _call(client, headers, ADMIN2, "POST", "reset-password", None).status_code == 200
    assert _call(client, headers, ADMIN2, "PUT", "group", {"group": "Redaktion"}).status_code == 200
    assert state["users"][ADMIN2]["groups"] == ["Redaktion"]
    state["users"][ADMIN2]["groups"] = ["Admins"]
    assert _call(client, headers, ADMIN2, "PUT", "enabled", {"enabled": False}).status_code == 200
    assert state["users"][ADMIN2]["enabled"] is False


def test_last_active_admin_protected(rules_client):
    client, headers, state = rules_client
    # ACTOR ist Admin, ADMIN2 der einzige andere aktive: danach ist ADMIN2 der letzte.
    state["users"][ACTOR]["enabled"] = False
    for action, body in (("group", {"group": "Lesend"}), ("enabled", {"enabled": False})):
        response = _call(client, headers, ADMIN2, "PUT", action, body)
        assert response.status_code == 409
        assert response.json()["detail"] == "Der letzte aktive Admin kann nicht entfernt werden"
    assert state["users"][ADMIN2]["groups"] == ["Admins"]
    assert state["users"][ADMIN2]["enabled"] is True
    assert not [c for c in state["calls"] if c[0] != "GET"]


def test_group_null_removes_access(rules_client):
    from app.user_admin_models import access_revoked_since

    client, headers, state = rules_client
    before = datetime.now(UTC) - timedelta(seconds=5)
    response = _call(client, headers, STUDENT, "PUT", "group", {"group": None})
    assert response.status_code == 200
    assert state["users"][STUDENT]["groups"] == []
    assert access_revoked_since(STUDENT, before) is True


def test_recovery_allowed_for_disabled_or_groupless(rules_client):
    client, headers, state = rules_client
    assert _call(client, headers, NOGROUP, "POST", "reset-password", None).status_code == 200
    response = _call(client, headers, NOGROUP, "PUT", "group", {"group": "Lesend"})
    assert response.status_code == 200
    assert state["users"][NOGROUP]["groups"] == ["Lesend"]


def test_audit_written_even_if_logout_fails(rules_client):
    client, headers, state = rules_client
    state["fail_logout"] = True
    response = _call(client, headers, STUDENT, "PUT", "group", {"group": "Redaktion"})
    assert response.status_code == 503
    entries = client.get("/api/admin/audit").json()
    assert [(e["action"], e["target_username"]) for e in entries] == [("update_group", "student")]
