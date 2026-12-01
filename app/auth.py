"""OpenID-Connect-Login gegen Keycloak (via authlib).

Der Login-Zustand liegt ausschliesslich in einem signierten, httponly
Session-Cookie (Starlette SessionMiddleware, siehe main.py) - es gibt
bewusst KEINEN serverseitigen Session-Store. Das Cookie-basierte
Sessionmodell bleibt unabhaengig von der persistenten PostgreSQL-Datenbank und
bedeutet:
ein Neustart der App invalidiert keine bestehenden Logins (das Cookie bleibt
gueltig, solange SECRET_KEY gleich bleibt), aber es gibt auch keine
lokale Session-Datenbank. Geschuetzte Anfragen pruefen die konkrete Keycloak-Sitzung und Gruppen.
"""
import logging
from urllib.parse import urlencode

from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, HTTPException, Request
# ANFANG GEÄNDERT ISSUE #60
from fastapi.responses import JSONResponse, RedirectResponse
# ENDE GEÄNDERT ISSUE #60
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import get_settings
from app.keycloak_admin import KeycloakAdmin

logger = logging.getLogger(__name__)
settings = get_settings()

router = APIRouter(prefix="/auth", tags=["auth"])

oauth = OAuth()
if settings.oidc_configured:
    # Bewusst KEINE automatische Discovery (server_metadata_url), sondern
    # alle Endpunkte einzeln, explizit gesetzt - mit unterschiedlichen Hosts
    # fuer zwei unterschiedliche Zielgruppen:
    #
    #   - authorize_url: wird als Redirect-Ziel an den BROWSER geschickt.
    #     Muss die oeffentliche, ueber nginx erreichbare URL sein.
    #   - access_token_url / userinfo_endpoint / jwks_uri: werden vom
    #     APP-CONTAINER SELBST aufgerufen (Server-zu-Server). "localhost"
    #     waere hier der App-Container selbst, nicht nginx/Keycloak -
    #     deshalb die interne, direkte Docker-Netzwerk-Adresse.
    #
    # Ein einzelnes per Discovery geladenes Dokument koennte das nicht
    # abbilden (Keycloak liefert wegen des fest gesetzten KC_HOSTNAME immer
    # dieselbe - oeffentliche - Basis-URL fuer ALLE Endpunkte zurueck,
    # unabhaengig vom aufrufenden Kanal).
    #
    # issuer wird trotzdem auf die oeffentliche URL gesetzt: Keycloak traegt
    # wegen KC_HOSTNAME immer diese URL als "iss"-Claim in ausgestellte
    # Tokens ein, unabhaengig davon, ueber welchen Kanal der Token-Tausch
    # tatsaechlich lief - die Claim-Validierung muss also darauf pruefen.
    internal_base = settings.oidc_issuer_internal or settings.oidc_issuer
    oauth.register(
        name="keycloak",
        client_id=settings.oidc_client_id,
        client_secret=settings.oidc_client_secret,
        authorize_url=f"{settings.oidc_issuer}/protocol/openid-connect/auth",
        access_token_url=f"{internal_base}/protocol/openid-connect/token",
        userinfo_endpoint=f"{internal_base}/protocol/openid-connect/userinfo",
        jwks_uri=f"{internal_base}/protocol/openid-connect/certs",
        issuer=settings.oidc_issuer,
        # PKCE (S256): pro Login ein Einmal-Geheimnis, das einen abgefangenen
        # Autorisierungscode wertlos macht. Keycloak erzwingt es fuer diesen
        # Client (keycloak/realm-export.json, pkce.code.challenge.method).
        client_kwargs={"scope": "openid email profile", "code_challenge_method": "S256"},
    )
else:
    logger.warning(
        "OIDC ist nicht konfiguriert (OIDC_ISSUER/OIDC_CLIENT_ID/OIDC_CLIENT_SECRET). "
        "Login-Routen sind inaktiv."
    )

# Pfade, die ohne Login erreichbar sein muessen: der Login-Flow selbst
# (sonst kaeme niemand mehr rein), statische Assets fuer die Login-Seite
# und der Healthcheck fuer Docker/Monitoring.
PUBLIC_PATH_PREFIXES = ("/auth/", "/static/")
PUBLIC_PATHS = {"/healthz"}

APP_ROLES = frozenset({"reader", "editor", "admin"})
ROLE_PERMISSIONS = {
    "read_centers": frozenset({"reader", "editor", "admin"}),
    "write_centers": frozenset({"editor", "admin"}),
#Benutzerverwaltung ausschließlich für admin
    "manage_users": frozenset({"admin"}),
}


def extract_app_roles(userinfo: dict) -> list[str]:
    """Liest nur bekannte App-Rollen aus den von OIDC bestätigten Claims aus."""
    claim = userinfo.get("roles")
    if not isinstance(claim, list):
        return []
    return sorted({role for role in claim if isinstance(role, str) and role in APP_ROLES})


def has_permission(user: dict | None, permission: str) -> bool:
    """Prüft, ob die App-Rollen der Person die angefragte Berechtigung abdecken."""
    if permission not in ROLE_PERMISSIONS or not isinstance(user, dict):
        return False
    roles = user.get("roles")
    if not isinstance(roles, list):
        return False
    return bool(set(roles) & ROLE_PERMISSIONS[permission])


def require_permission(permission: str):
    """Erzeugt eine FastAPI-Abhängigkeit, die eine Berechtigung serverseitig erzwingt."""
    async def check_permission(request: Request) -> dict:
        """Liest die Sitzung und verweigert Anfragen ohne passende Rolle."""
        if not settings.auth_enabled:
            return {}
        user = request.session.get("user")
        if not has_permission(user, permission):
            raise HTTPException(status_code=403, detail="Keine ausreichende Berechtigung")
        return user

    return check_permission

async def validate_keycloak_session(user: dict) -> bool:
    uid, sid = user.get("sub"), user.get("sid")
    if not uid or not sid:
        return False
    async with KeycloakAdmin() as kc:
        try:
            account = await kc.request("GET", f"users/{uid}")
            if not account or not account.get("enabled"):
                return False
            sessions = await kc.request("GET", f"users/{uid}/sessions")
            if not any(session.get("id") == sid for session in sessions):
                return False
            groups = await kc.user_groups(uid)
            ids = await kc.groups()
        except HTTPException as exc:
            if exc.status_code == 404:
                return False
            raise
        mapping = {ids["Lesend"]: "reader", ids["Redaktion"]: "editor", ids["Admins"]: "admin"}
        user["roles"] = sorted({mapping[g["id"]] for g in groups if g.get("id") in mapping})
        return bool(user["roles"])

class LoginRequiredMiddleware(BaseHTTPMiddleware):
    """Erzwingt einen gueltigen Keycloak-Login fuer alle uebrigen Routen.

    Greift nur, wenn AUTH_ENABLED=true (Default, siehe config.py) - der
    Fail-Fast-Check in main.py stellt sicher, dass dieser Zustand nur
    zusammen mit vollstaendig konfiguriertem OIDC erreicht wird.
    """

    async def dispatch(self, request: Request, call_next):
        """Leitet nicht angemeldete Anfragen auf die Keycloak-Anmeldung um."""
        if not settings.auth_enabled:
            return await call_next(request)

        path = request.url.path
        if path in PUBLIC_PATHS or path.startswith(PUBLIC_PATH_PREFIXES):
            return await call_next(request)

        user = request.session.get("user")
        if not user:
            next_qs = urlencode({"next": path})
            return RedirectResponse(url=f"/auth/login?{next_qs}")

 # ANFANG GEÄNDERT ISSUE #60
        if settings.keycloak_admin_enabled:
            try:
                valid = await validate_keycloak_session(user)
            except HTTPException:
                return JSONResponse({"detail": "Anmeldung momentan nicht pruefbar"}, status_code=503)
            if not valid:
                request.session.clear()
                return JSONResponse({"detail": "Sitzung nicht mehr gueltig"}, status_code=403)
 # ENDE GEÄNDERT ISSUE #60
        return await call_next(request)


@router.get("/login")
async def login(request: Request, next: str = "/"):
    """Startet den Keycloak-Login und speichert ein internes Rücksprungziel."""
    # Offener Redirect vermeiden: nur pfadrelative Ziele innerhalb der
    # eigenen App zulassen, keine absoluten/fremden URLs aus dem Query-Param.
    safe_next = next if next.startswith("/") and not next.startswith("//") else "/"
    request.session["post_login_redirect"] = safe_next

    redirect_uri = str(request.url_for("auth_callback"))
    return await oauth.keycloak.authorize_redirect(request, redirect_uri)


@router.get("/callback", name="auth_callback")
async def callback(request: Request):
    """Übernimmt die bestätigte Identität und Rollen nach dem OIDC-Login."""
    token = await oauth.keycloak.authorize_access_token(request)
    userinfo = token.get("userinfo") or await oauth.keycloak.userinfo(token=token)

    session_id = (token.get("userinfo") or {}).get("sid") or userinfo.get("sid") or token.get("session_state")
   # ANFANG GEÄNDERT ISSUE #60
    if settings.keycloak_admin_enabled and not session_id:
        request.session.clear()
        raise HTTPException(503, "Keycloak-Sitzungs-ID fehlt")
    # ENDE GEÄNDERT ISSUE #60
    
    request.session["user"] = {
        "sid": session_id,
        "sub": userinfo.get("sub"),
        "email": userinfo.get("email"),
        "name": userinfo.get("name") or userinfo.get("preferred_username"),
        # Issue #85: landet als manuell_geaendert_von im Sperrvermerk.
        "preferred_username": userinfo.get("preferred_username"),
        "roles": extract_app_roles(userinfo),
    }
    # id_token wird fuer den vollstaendigen Logout (End-Session bei Keycloak,
    # nicht nur lokal) gebraucht.
    request.session["id_token"] = token.get("id_token")

    destination = request.session.pop("post_login_redirect", "/")
    return RedirectResponse(url=destination)


@router.get("/logout")
async def logout(request: Request):
    """Löscht die App-Sitzung und meldet die Person bei Keycloak ab."""
    id_token = request.session.pop("id_token", None)
    request.session.clear()

    if not settings.oidc_configured:
        return RedirectResponse(url="/")

    # Wie bei authorize_url (siehe oben): end_session_endpoint ist ein
    # Redirect-Ziel fuer den BROWSER, muss also die oeffentliche URL sein.
    end_session_endpoint = f"{settings.oidc_issuer}/protocol/openid-connect/logout"
    params = {"post_logout_redirect_uri": str(request.url_for("index"))}
    if id_token:
        params["id_token_hint"] = id_token
    return RedirectResponse(url=f"{end_session_endpoint}?{urlencode(params)}")


@router.get("/me")
async def me(request: Request):
    """Kleiner Debug-/Statusendpunkt: zeigt, wer laut Session eingeloggt ist."""
    return request.session.get("user") or {"authenticated": False}
