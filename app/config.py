"""Zentrale Konfiguration der Anwendung.

Alle Werte kommen ueber Umgebungsvariablen (siehe .env.example) und damit
ueber Docker Compose / systemd-Umgebungsdateien auf dem Ubuntu-Server rein.
Es werden bewusst KEINE Secrets im Code oder in diesem Repository abgelegt.
"""
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Werte, die erkennbar nur Platzhalter aus .env.example/config.py sind.
PLACEHOLDER_VALUES = {"", "change-me", "insecure-dev-secret-change-me"}
MIN_SECRET_KEY_LENGTH = 32


def is_placeholder(value: str | None) -> bool:
    return (value or "").strip() in PLACEHOLDER_VALUES


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Pflegezentren-Finder"
    environment: str = "development"  # development | production
    log_level: str = "info"

    # Kommagetrennte Liste erlaubter Origins fuer CORS (nur relevant, falls die
    # API von einem separaten Frontend-Origin aus angesprochen wird).
    allowed_origins: str = "http://localhost:8000"

    # PostgreSQL-Verbindung. Compose setzt den Hostnamen des app-db-Dienstes;
    # SQLAlchemy URL.create uebernimmt die sichere Behandlung des Passworts.
    app_db_host: str = "localhost"
    app_db_port: int = 5432
    app_db_name: str = "pflegedb"
    app_db_user: str = "pl2"
    app_db_password: str = ""
    database_url: str | None = None

    # AP5: Grenzwerte fuer die BCC-Aufteilung (siehe docs/AP5_EMAIL_HISTORY.md).
    # Hoechstens 20 Empfaenger pro E-Mail; zusaetzlich begrenzte mailto:-Linklaenge,
    # weil Mailprogramme (z.B. Outlook) sehr lange Links abschneiden.
    mail_bcc_batch_size: int = Field(default=20, ge=1, le=20)
    mail_max_mailto_length: int = Field(default=1800, ge=256, le=8000)

    # Schluessel zum Signieren des Session-Cookies (Login-Zustand). MUSS in
    # der Produktivumgebung ueberschrieben werden - siehe main.py, wo bei
    # is_production der unveraenderte Default hart abgelehnt wird.
    secret_key: str = "insecure-dev-secret-change-me"

    # Login-Pflicht fuer die gesamte Anwendung (ausser /auth/*, /static/*,
    # /healthz). Default = an (secure by default). Fuer schnelle lokale
    # UI-/Datenexploration ohne Keycloak explizit auf false setzen - siehe
    # docs/ARCHITEKTUR.md (Sicherheitskonzept) fuer die Begruendung und
    # docs/BETRIEB.md (Server-Inbetriebnahme) fuer den Bootstrapping-Ablauf.
    auth_enabled: bool = True

    # OIDC-Zugangsdaten fuer die Keycloak-Anbindung. Reihenfolge beim
    # erstmaligen Aufsetzen: Keycloak starten -> Client-Secret aus der
    # Admin-Konsole kopieren -> hier eintragen -> App (neu) starten.
    # Siehe docs/BETRIEB.md, Server-Inbetriebnahme.
    oidc_issuer: str | None = None
    oidc_client_id: str | None = None
    oidc_client_secret: str | None = None

    # Optional: abweichende Issuer-URL, unter der der APP-CONTAINER SELBST
    # Keycloak erreicht (Server-zu-Server: Discovery-Dokument, Token-Tausch,
    # Userinfo). "localhost" bedeutet im App-Container den App-Container
    # selbst, NICHT den nginx-Container - deshalb reicht OIDC_ISSUER (die
    # oeffentliche, browserseitige URL) hierfuer nicht aus. Faellt auf
    # OIDC_ISSUER zurueck, wenn nicht gesetzt (z.B. bei einem Setup ohne
    # Docker-Netzwerk-Trennung). Siehe app/auth.py.
    oidc_issuer_internal: str | None = None

    #eingeschraenkter Keycloak-Service-Account
    keycloak_admin_enabled: bool = False
    keycloak_admin_client_id: str = "pflege-finder-admin"
    keycloak_admin_client_secret: str | None = None
    
    @property
    def allowed_origins_list(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def secret_key_is_weak(self) -> bool:
        return is_placeholder(self.secret_key) or len(self.secret_key) < MIN_SECRET_KEY_LENGTH

    @property
    def oidc_configured(self) -> bool:
        return not any(
            is_placeholder(v) for v in (self.oidc_issuer, self.oidc_client_id, self.oidc_client_secret)
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
