"""Sofortiger Rechte-Widerruf fuer die Benutzerverwaltung.

Die Rollen einer Person stehen im signierten Session-Cookie. Aendert oder
sperrt eine Admin-Person ein Konto, kennt das Cookie die Aenderung nicht.
Deshalb merkt sich die App in der Tabelle user_access_revocation, WANN der
Zugriff einer Person zuletzt widerrufen wurde. Die Middleware (app/auth.py)
vergleicht diesen Zeitpunkt mit dem Anmeldezeitpunkt (login_at) in der
Sitzung: Wer sich vor dem Widerruf angemeldet hat, muss sich neu anmelden.
Dafuer ist keine Anfrage an Keycloak noetig.

Die Tabelle wird beim App-Start angelegt (wie mail_history, siehe
app/mail_models.py), damit auch bestehende Datenbanken sie ohne manuellen
Eingriff erhalten.
"""

from datetime import UTC, datetime

from sqlalchemy import DateTime, String, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Mapped, mapped_column

import app.database as database
from app.database import Base

# Feste, frei gewaehlte Nummer fuer die PostgreSQL-Advisory-Lock-Sperre beim
# Anlegen der Tabellen (kollidiert nicht mit mail_models/maintenance).
_CREATE_TABLE_LOCK_ID = 5_020_002


class UserAccessRevocation(Base):
    __tablename__ = "user_access_revocation"

    # Keycloak-Benutzer-ID (sub)
    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    revoked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


def ensure_user_admin_tables(engine: Engine) -> None:
    """Legt die Tabellen dieses Moduls an, falls sie fehlen (mit Advisory-Lock)."""
    with engine.begin() as connection:
        if connection.dialect.name == "postgresql":
            connection.execute(
                text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": _CREATE_TABLE_LOCK_ID}
            )
        Base.metadata.create_all(
            bind=connection, tables=[UserAccessRevocation.__table__], checkfirst=True
        )


def _as_utc(value: datetime) -> datetime:
    """SQLite liefert naive Zeitstempel zurueck; sie wurden als UTC gespeichert."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def revoke_access(user_id: str) -> None:
    """Merkt sich jetzt als Widerrufszeitpunkt fuer die Person (Upsert)."""
    now = datetime.now(UTC)
    with database.SessionLocal() as db:
        row = db.get(UserAccessRevocation, user_id)
        if row is None:
            db.add(UserAccessRevocation(user_id=user_id, revoked_at=now))
        else:
            row.revoked_at = now
        db.commit()


def access_revoked_since(user_id: str, login_at: datetime) -> bool:
    """True, wenn der Zugriff nach dem Anmeldezeitpunkt widerrufen wurde."""
    with database.SessionLocal() as db:
        row = db.get(UserAccessRevocation, user_id)
        if row is None:
            return False
        return _as_utc(row.revoked_at) > _as_utc(login_at)
