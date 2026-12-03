#geschuetzte Benutzerverwaltung

import asyncio
import hmac
import logging
import re
import secrets
from urllib.parse import quote, urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.auth import require_permission
from app.config import get_settings
from app.keycloak_admin import GROUPS, KeycloakAdmin
from app.user_admin_models import last_logins, read_audit, revoke_access, write_audit

logger = logging.getLogger(__name__)


async def verify_admin_account(user_id: str) -> bool:
    """Prueft frisch in Keycloak: Konto aktiv und in der Gruppe Admins."""
    async with KeycloakAdmin() as kc:
        try:
            account = await kc.request("GET", f"users/{quote(user_id, safe='')}")
            if not account or not account.get("enabled"):
                return False
            groups = await kc.user_groups(user_id)
        except HTTPException as exc:
            if exc.status_code == 404:
                return False
            raise
    return any(g.get("name") == "Admins" for g in groups)


# niemals Admin-API ohne echte Admin-Sitzung
async def require_admin_session(user: dict =
    Depends(require_permission("manage_users"))):
    if not get_settings().auth_enabled or not get_settings().keycloak_admin_enabled or not user:
        raise HTTPException(403, 'Admin-Anmeldung erforderlich')
    user_id = user.get("sub")
    if not user_id:
        raise HTTPException(403, "Admin-Anmeldung erforderlich")
    if not await verify_admin_account(user_id):
        raise HTTPException(403, "Admin-Rechte in Keycloak nicht mehr vorhanden - bitte neu anmelden")
    return user

router = APIRouter(prefix='/api/admin', tags=['admin'], dependencies=[Depends(require_admin_session)])
UID_RE = re.compile(r'^[0-9a-fA-F-]{36}$')

class CreateUser(BaseModel):
    username: str = Field(min_length=3, max_length=100, pattern=r'^[a-zA-Z0-9._@-]+$')
    email: str = Field(min_length=3, max_length=254)
    # Das temporaere Passwort wird ausschliesslich serverseitig erzeugt.
    group: str
    firstName: str | None = Field(default=None, max_length=100)
    lastName: str | None = Field(default=None, max_length=100)


class ProfileUpdate(BaseModel):
    # Nur diese Felder duerfen geaendert werden; alles andere wird mit 422 abgelehnt.
    model_config = ConfigDict(extra='forbid')
    firstName: str | None = Field(default=None, max_length=100)
    lastName: str | None = Field(default=None, max_length=100)
    email: str | None = Field(default=None, min_length=3, max_length=254)

    @model_validator(mode='after')
    def at_least_one(self):
        if not self.model_fields_set:
            raise ValueError('Mindestens ein Feld angeben')
        return self


class DeleteUser(BaseModel):
    confirm_username: str = Field(min_length=1, max_length=100)


class EnabledUpdate(BaseModel):
    enabled: bool

class GroupUpdate(BaseModel):
    group: str | None


def validate_uid(uid):
    if not UID_RE.fullmatch(uid):
        raise HTTPException(422, 'Ungueltige Benutzer-ID')
    return uid

def is_service_account(user):
    return bool(user.get('serviceAccountClientId')) or (
        user.get('username') or ''
    ).casefold().startswith('service-account-')


async def target_user(kc, uid, request):
    """Ziel einer Verwaltungsaktion: nicht das eigene Konto, kein technisches Konto."""
    if uid == (request.session.get('user') or {}).get('sub'):
        raise HTTPException(409, 'Eigenes Konto ueber Mein Konto verwalten')
    user = await kc.request('GET', f'users/{uid}')
    if not user:
        raise HTTPException(404, 'Benutzer nicht gefunden')
    if is_service_account(user):
        raise HTTPException(403, 'Technische Konten sind geschuetzt')
    return user


async def ensure_not_last_admin(kc, uid):
    """Verhindert, dass das einzige aktive Mitglied der Gruppe Admins entfernt wird."""
    if not any(g.get('name') == 'Admins' for g in await kc.user_groups(uid)):
        return
    admin_id = (await kc.groups()).get('Admins')
    if not admin_id:
        return
    active = [m['id'] for m in await kc.group_members(admin_id) if m.get('enabled')]
    if active == [uid]:
        raise HTTPException(409, 'Der letzte aktive Admin kann nicht entfernt werden')


def valid_email(email):
    return '@' in email and not email.startswith('@') and not email.endswith('@')


def check_csrf(request: Request):
    # Ein einmaliges Token ist in der signierten App-Session hinterlegt und
    # muss in einem nicht-simple Request-Header zurueckgesendet werden.
    token = request.session.get('admin_csrf')
    supplied = request.headers.get('x-csrf-token', '')
    if not isinstance(token, str) or not token or not hmac.compare_digest(token, supplied):
        raise HTTPException(403, 'CSRF-Pruefung fehlgeschlagen')
    origin = request.headers.get('origin')
    if origin:
        actual = urlsplit(origin)
        expected = request.url
        if actual.scheme != expected.scheme or actual.netloc != expected.netloc:
            raise HTTPException(403, 'Ungueltiger Origin')


def audit(request, action, uid, username, detail=''):
    write_audit(request.session.get('user') or {}, action, uid, username or '', detail)


@router.get('/audit')
async def list_audit(
    limit: int = Query(50, ge=1, le=100),
    before: int | None = Query(None, ge=1, le=2**63 - 1),
):
    return read_audit(limit, before)


SETUP_ACTIONS = ('UPDATE_PASSWORD', 'CONFIGURE_TOTP')


def top_group(groups):
    """Hoechste Gruppe als wirksame App-Rolle: Admins > Redaktion > Lesend."""
    for name in ('Admins', 'Redaktion', 'Lesend'):
        if name in groups:
            return name
    return None


@router.get('/users')
async def list_users(request: Request):
    own_id = (request.session.get('user') or {}).get('sub')
    async with KeycloakAdmin() as kc:
        users = await kc.request(
            'GET', 'users', params={'briefRepresentation': 'false', 'max': 1000})
        users = [u for u in (users or []) if not is_service_account(u)]
        group_ids = await kc.groups()
        names = list(group_ids)
        member_lists = await asyncio.gather(*(kc.group_members(group_ids[n]) for n in names))
        group_of = {}
        for name, members in zip(names, member_lists, strict=True):
            for member in members:
                group_of.setdefault(member['id'], []).append(name)

        # Sperr-Status nur fuer aktive Konten, hoechstens 8 Abfragen gleichzeitig.
        limit = asyncio.Semaphore(8)

        async def locked(uid):
            async with limit:
                try:
                    return await kc.is_locked(uid)
                except HTTPException as exc:
                    # Ein einzelner Fehler darf die Liste nicht kippen: als nicht gesperrt werten.
                    logger.warning('Sperr-Status nicht lesbar (id=%s, HTTP %s)', uid, exc.status_code)
                    return False

        active = [u['id'] for u in users if u.get('enabled', False)]
        flags = await asyncio.gather(*(locked(uid) for uid in active))
        locks = dict(zip(active, flags, strict=True))

    logins = last_logins([u['id'] for u in users])
    result = []
    for u in users:
        uid = u['id']
        pending = [a for a in SETUP_ACTIONS if a in (u.get('requiredActions') or [])]
        enabled = u.get('enabled', False)
        if not enabled:
            status = 'deaktiviert'
        elif locks.get(uid):
            status = 'gesperrt'
        elif pending:
            status = 'einrichtung_offen'
        else:
            status = 'aktiv'
        groups = group_of.get(uid, [])
        login = logins.get(uid)
        result.append({
            'id': uid, 'username': u.get('username', ''),
            'firstName': u.get('firstName', ''), 'lastName': u.get('lastName', ''),
            'email': u.get('email', ''), 'enabled': enabled,
            'group': top_group(groups),
            'status': status, 'setup_pending': pending,
            'last_login': login.isoformat() if login else None,
            'is_self': uid == own_id, 'can_manage': uid != own_id,
        })
    return result


@router.post('/users', status_code=201)
async def create_user(payload: CreateUser, request: Request):
    check_csrf(request)
    if payload.group not in GROUPS:
        raise HTTPException(422, 'Ungueltige Zugriffsgruppe')
    if not valid_email(payload.email):
        raise HTTPException(422, 'Ungueltige E-Mail-Adresse')
    if payload.username.casefold().startswith('service-account-'):
        raise HTTPException(422, 'Reservierter Benutzername')
    password = generate_password(payload.username, payload.email)
    body = {
        'username': payload.username,
        'email': str(payload.email),
        'enabled': False,
        'emailVerified': False,
        'requiredActions': ['UPDATE_PASSWORD', 'CONFIGURE_TOTP'],
        'credentials': [{'type': 'password', 'value': password, 'temporary': True}],
    }
    if payload.firstName:
        body['firstName'] = payload.firstName
    if payload.lastName:
        body['lastName'] = payload.lastName
    async with KeycloakAdmin() as kc:
        await kc.groups()  # Fail-fast bei falscher Realm-Konfiguration
        await kc.request('POST', 'users', json=body)
        matches = await kc.request(
            'GET',
            'users', 
            params={
                'username': payload.username,
                'exact': 'true',
                'max': 2
            }
        )
        
        if len(matches) != 1:
            raise HTTPException(502, 'Benutzer erstellt, Gruppenzuweisung muss manuell geprueft werden')
        uid = matches[0]['id']
        # Keycloak speichert Benutzernamen klein: den gespeicherten Namen zurueckgeben.
        username = matches[0].get('username') or payload.username
        try:
            await kc.set_group(uid, payload.group)
            await kc.request('PUT', f'users/{uid}', json={'enabled': True})
        except HTTPException:
            # Keine stillschweigend nutzbaren Konten ohne zugewiesene Gruppe.
            await kc.request('PUT', f'users/{uid}', json={'enabled': False})
            raise
    audit(request, 'create_user', uid, username)
    return password_response(uid, password, status_code=201, username=username)


@router.patch('/users/{uid}')
async def update_profile(uid: str, payload: ProfileUpdate, request: Request):
    check_csrf(request)
    uid = validate_uid(uid)
    changes = {k: getattr(payload, k) for k in payload.model_fields_set}
    if changes.get('email') is not None and not valid_email(changes['email']):
        raise HTTPException(422, 'Ungueltige E-Mail-Adresse')
    async with KeycloakAdmin() as kc:
        target = await target_user(kc, uid, request)
        try:
            await kc.request('PUT', f'users/{uid}', json=changes)
        except HTTPException as exc:
            if exc.status_code == 409:
                raise HTTPException(409, 'E-Mail bereits vergeben') from exc
            raise
    audit(request, 'update_profile', uid, target.get('username'), ', '.join(sorted(changes)))
    return {'id': uid, **changes}


@router.post('/users/{uid}/unlock')
async def unlock_user(uid: str, request: Request):
    check_csrf(request)
    uid = validate_uid(uid)
    async with KeycloakAdmin() as kc:
        target = await target_user(kc, uid, request)
        await kc.unlock(uid)
    audit(request, 'unlock_user', uid, target.get('username'))
    return {'id': uid}


@router.delete('/users/{uid}')
async def delete_user(uid: str, payload: DeleteUser, request: Request):
    check_csrf(request)
    uid = validate_uid(uid)
    async with KeycloakAdmin() as kc:
        target = await target_user(kc, uid, request)
        username = target.get('username') or ''
        if payload.confirm_username.casefold() != username.casefold():
            raise HTTPException(422, 'Benutzername stimmt nicht ueberein')
        await ensure_not_last_admin(kc, uid)
        # Widerruf zuerst, damit er auch bei einem Fehler beim Loeschen gilt.
        revoke_access(uid)
        await kc.request('DELETE', f'users/{uid}')
    audit(request, 'delete_user', uid, username)
    return {'id': uid}


@router.put('/users/{uid}/enabled')
async def update_enabled(uid: str, payload: EnabledUpdate, request: Request):
    check_csrf(request)
    uid = validate_uid(uid)
    async with KeycloakAdmin() as kc:
        target = await target_user(kc, uid, request)
        if not payload.enabled:
            await ensure_not_last_admin(kc, uid)
        await kc.request('PUT', f'users/{uid}', json={'enabled': payload.enabled})
        # Widerruf und Protokoll sofort nach der Aenderung, auch falls das Logout unten scheitert.
        revoke_access(uid)
        audit(request, 'enable_user' if payload.enabled else 'disable_user', uid, target.get('username'))
        if not payload.enabled:
            await kc.request('POST', f'users/{uid}/logout')
    return {'id': uid, 'enabled': payload.enabled}


@router.put('/users/{uid}/group')
async def update_group(uid: str, payload: GroupUpdate, request: Request):
    check_csrf(request)
    uid = validate_uid(uid)
    if payload.group is not None and payload.group not in GROUPS:
        raise HTTPException(422, 'Ungueltige Zugriffsgruppe')
    async with KeycloakAdmin() as kc:
        target = await target_user(kc, uid, request)
        current = await kc.user_groups(uid)
        if payload.group != 'Admins':
            await ensure_not_last_admin(kc, uid)
        old_groups = [g['name'] for g in current if g.get('name') in GROUPS]
        await kc.set_group(uid, payload.group)
        revoke_access(uid)
        detail = f"{', '.join(old_groups) or '\u2013'} \u2192 {payload.group or '\u2013'}"
        audit(request, 'update_group', uid, target.get('username'), detail)
        await kc.request('POST', f'users/{uid}/logout')
    return {'id': uid, 'group': payload.group}

@router.post('/users/{uid}/logout')
async def logout_user(uid: str, request: Request):
    check_csrf(request)
    uid = validate_uid(uid)
    async with KeycloakAdmin() as kc:
        target = await target_user(kc, uid, request)
        revoke_access(uid)
        await kc.request('POST', f'users/{uid}/logout')
    audit(request, 'logout_user', uid, target.get('username'))
    return {'id': uid}

@router.post('/users/{uid}/reset-otp')
async def reset_otp(uid: str, request: Request):
    check_csrf(request)
    uid = validate_uid(uid)
    async with KeycloakAdmin() as kc:
        user = await target_user(kc, uid, request)
        actions = list(set(user.get('requiredActions') or []) | {'CONFIGURE_TOTP'})
        await kc.request('PUT', f'users/{uid}', json={'requiredActions': actions})
        for credential in await kc.request('GET', f'users/{uid}/credentials'):
            if credential.get('type') == 'otp':
                from urllib.parse import quote
                await kc.request('DELETE', f'users/{uid}/credentials/{quote(credential["id"], safe="")}')
        revoke_access(uid)
        audit(request, 'reset_otp', uid, user.get('username'))
        await kc.request('POST', f'users/{uid}/logout')
    return {'id': uid}

def generate_password(username: str, email: str) -> str:
    # 32 zufaellige Bytes; keine menschenlesbaren oder wiederverwendeten Vorgaben.
    for _ in range(10):
        password = secrets.token_urlsafe(32)
        if all(value.casefold() not in password.casefold() for value in (username, email) if value):
            return password
    raise HTTPException(503, "Startpasswort konnte nicht erzeugt werden")


def password_response(uid: str, password: str, status_code: int = 200, **extra):
    return JSONResponse(
        {'id': uid, 'temporary_password': password, **extra},
        status_code=status_code,
        headers={'Cache-Control': 'no-store', 'Pragma': 'no-cache'},
    )


@router.post('/users/{uid}/reset-password')
async def reset_password(uid: str, request: Request):
    check_csrf(request)
    uid = validate_uid(uid)
    async with KeycloakAdmin() as kc:
        user = await target_user(kc, uid, request)
        password = generate_password(user.get('username') or '', user.get('email') or '')
        await kc.request('PUT', f'users/{uid}/reset-password', json={
            'type': 'password', 'value': password, 'temporary': True,
        })
        # Altes Passwort ist ungueltig: Zugriff sofort widerrufen, auch wenn
        # das Beenden der Keycloak-Sitzung unten scheitern sollte.
        revoke_access(uid)
        warning = None
        try:
            await kc.request('POST', f'users/{uid}/logout')
        except HTTPException:
            # Passwort ist bereits geaendert und der Zugriff widerrufen: das Passwort
            # muss trotzdem ausgeliefert werden, sonst waere das Konto unbenutzbar.
            # Kein Klartext im Log.
            warning = 'Sitzungen konnten nicht beendet werden'
    audit(request, 'reset_password', uid, user.get('username'),
          'Sitzungen nicht beendet' if warning else '')
    if warning:
        return password_response(uid, password, warning=warning)
    return password_response(uid, password)
