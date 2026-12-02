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

import logging
from datetime import UTC, datetime

from sqlalchemy import BigInteger, DateTime, Identity, Index, Integer, String, func, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Mapped, mapped_column

import app.database as database
from app.database import Base

logger = logging.getLogger(__name__)

# Feste, frei gewaehlte Nummer fuer die PostgreSQL-Advisory-Lock-Sperre beim
# Anlegen der Tabellen (kollidiert nicht mit mail_models/maintenance).
_CREATE_TABLE_LOCK_ID = 5_020_002


class UserAccessRevocation(Base):
    __tablename__ = "user_access_revocation"

    # Keycloak-Benutzer-ID (sub)
    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    revoked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class UserLastLogin(Base):
    __tablename__ = "user_last_login"

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    last_login_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class UserAdminAudit(Base):
    """Protokoll der Aktionen in der Benutzerverwaltung (nie mit Passwoertern)."""

    __tablename__ = "user_admin_audit"
    __table_args__ = (Index("ix_user_admin_audit_created_at", "created_at"),)

    # SQLite (Tests) kennt Autoincrement nur fuer INTEGER.
    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), Identity(), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    actor_id: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_username: Mapped[str] = mapped_column(String(255), nullable=False)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    target_id: Mapped[str] = mapped_column(String(64), nullable=False)
    target_username: Mapped[str] = mapped_column(String(255), nullable=False)
    detail: Mapped[str] = mapped_column(String(255), nullable=False, default="")


def ensure_user_admin_tables(engine: Engine) -> None:
    """Legt die Tabellen dieses Moduls an, falls sie fehlen (mit Advisory-Lock)."""
    with engine.begin() as connection:
        if connection.dialect.name == "postgresql":
            connection.execute(
                text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": _CREATE_TABLE_LOCK_ID}
            )
        Base.metadata.create_all(
            bind=connection, tables=[
                UserAccessRevocation.__table__,
                UserLastLogin.__table__,
                UserAdminAudit.__table__,
            ],
            checkfirst=True,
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


def record_login(user_id: str) -> None:
    """Merkt sich die letzte Anmeldung (Upsert). Fehler werden nur geloggt."""
    try:
        now = datetime.now(UTC)
        with database.SessionLocal() as db:
            row = db.get(UserLastLogin, user_id)
            if row is None:
                db.add(UserLastLogin(user_id=user_id, last_login_at=now))
            else:
                row.last_login_at = now
            db.commit()
    except Exception:
        logger.exception("Letzte Anmeldung konnte nicht gespeichert werden")


def last_logins(user_ids: list[str]) -> dict[str, datetime]:
    """Letzte Anmeldung je Person (UTC); Personen ohne Eintrag fehlen."""
    if not user_ids:
        return {}
    with database.SessionLocal() as db:
        rows = db.execute(
            select(UserLastLogin.user_id, UserLastLogin.last_login_at).where(
                UserLastLogin.user_id.in_(user_ids)
            )
        ).all()
    return {user_id: _as_utc(value) for user_id, value in rows}


def write_audit(
    actor: dict, action: str, target_id: str, target_username: str, detail: str = ""
) -> None:
    """Protokolliert eine Aktion. Fehler werden geloggt und nie geworfen."""
    try:
        with database.SessionLocal() as db:
            db.add(
                UserAdminAudit(
                    actor_id=str(actor.get("sub") or "unknown")[:64],
                    actor_username=str(actor.get("preferred_username") or "")[:255],
                    action=action,
                    target_id=target_id[:64],
                    target_username=(target_username or "")[:255],
                    detail=(detail or "")[:255],
                )
            )
            db.commit()
    except Exception:
        logger.exception("Protokolleintrag konnte nicht geschrieben werden (action=%s)", action)


def read_audit(limit: int, before: int | None) -> list[dict]:
    """Neueste Eintraege zuerst; `before` = nur Eintraege mit kleinerer id."""
    query = select(UserAdminAudit).order_by(UserAdminAudit.id.desc()).limit(limit)
    if before is not None:
        query = query.where(UserAdminAudit.id < before)
    with database.SessionLocal() as db:
        rows = db.scalars(query).all()
        return [
            {
                "id": row.id,
                "created_at": _as_utc(row.created_at).isoformat(),
                "actor_username": row.actor_username,
                "action": row.action,
                "target_username": row.target_username,
                "detail": row.detail,
            }
            for row in rows
        ]
