"""Seite der Benutzerverwaltung: Gerüst, Skript-Einbindung und Rechte."""
import re
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

USER_IDS = [
    "users-chips", "users-search", "users-table-body", "users-list-message",
    "user-create-open", "user-drawer", "user-create-form",
    "temporary-password-dialog", "temporary-password-value", "temporary-password-copy",
    "user-action-dialog", "users-audit-list", "users-audit-more",
    "users-audit-message",
]


def _page(make_app, monkeypatch, role):
    app = make_app(
        AUTH_ENABLED="true", OIDC_ISSUER="https://example.test/idp/realms/hfh-pflege",
        OIDC_CLIENT_ID="pflege-finder", OIDC_CLIENT_SECRET="login-test",
        KEYCLOAK_ADMIN_ENABLED="true", KEYCLOAK_ADMIN_CLIENT_SECRET="admin-test",
    )
    from app.auth import oauth
    from app.routers import admin

    async def login(request):
        return {"userinfo": {"sub": "actor", "sid": "s", "roles": [role]}}

    monkeypatch.setattr(oauth.keycloak, "authorize_access_token", login)
    monkeypatch.setattr(admin, "verify_admin_account", AsyncMock(return_value=True))
    with TestClient(app) as client:
        assert client.get("/auth/callback", follow_redirects=False).status_code == 307
        page = client.get("/")
        assert page.status_code == 200
        return page.text


@pytest.fixture
def admin_page(make_app, monkeypatch):
    return _page(make_app, monkeypatch, "admin")


def _users_section(html):
    match = re.search(r'<section class="page-view" id="view-benutzer".*?<!-- Ende Benutzerverwaltung -->',
                      html, re.S)
    assert match, "Bereich der Benutzerverwaltung fehlt"
    return match.group(0)


@pytest.mark.parametrize("element_id", USER_IDS)
def test_admin_page_has_user_admin_ids(admin_page, element_id):
    assert f'id="{element_id}"' in admin_page


def test_admin_page_loads_users_js_after_main_js(admin_page):
    main = admin_page.index('src="/static/js/main.js?v=')
    users = admin_page.index('src="/static/js/users.js?v=')
    assert main < users


def test_admin_page_shows_header_and_roles(admin_page):
    section = _users_section(admin_page)
    assert "+ Benutzer anlegen" in section
    assert "<details" in section


def test_user_section_has_no_inline_handlers(admin_page):
    section = _users_section(admin_page)
    assert not re.search(r"\son[a-z]+\s*=", section)
    assert "<script" not in section


def test_editor_gets_no_user_admin(make_app, monkeypatch):
    html = _page(make_app, monkeypatch, "editor")
    assert "users.js" not in html
    assert 'id="user-drawer"' not in html
    assert 'id="view-benutzer"' not in html


MENU_TEXTS = [
    "Gruppe ändern", "Bearbeiten", "Passwort zurücksetzen", "OTP zurücksetzen", "Entsperren",
    "Sitzungen beenden", "Deaktivieren", "Aktivieren", "Löschen",
]


def test_user_menu_template_lists_actions_in_order(admin_page):
    section = _users_section(admin_page)
    match = re.search(r'<template id="user-menu-template">(.*?)</template>', section, re.S)
    assert match, "Vorlage für das Aktionen-Menü fehlt"
    menu = match.group(1)
    assert 'role="menu"' in menu
    items = re.findall(r'role="menuitem"[^>]*>([^<]+)<', menu)
    assert [text.strip() for text in items] == MENU_TEXTS
    assert 'role="separator"' in menu
    assert menu.index('role="separator"') < menu.index("Löschen")


def test_action_dialog_and_password_dialog_are_native_dialogs(admin_page):
    section = _users_section(admin_page)
    assert re.search(r'<dialog id="user-action-dialog"', section)
    assert re.search(r'<dialog id="temporary-password-dialog"', section)
    assert "Wird nur jetzt angezeigt – persönlich übergeben." in section
    assert re.search(r'<button type="button"[^>]*id="temporary-password-copy"[^>]*>Kopieren<', section)


def test_create_drawer_has_fields_and_groups(admin_page):
    section = _users_section(admin_page)
    form = re.search(r'<form id="user-create-form".*?</form>', section, re.S)
    assert form, "Formular zum Anlegen fehlt"
    form = form.group(0)
    for name in ("firstName", "lastName", "username", "email", "group"):
        assert f'name="{name}"' in form
    assert re.findall(r'<option value="(\w+)"', form) == ["Lesend", "Redaktion", "Admins"]
    assert "Abbrechen" in form
