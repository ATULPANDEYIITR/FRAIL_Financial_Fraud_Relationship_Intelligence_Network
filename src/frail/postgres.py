"""PostgreSQL persistence for named users, sessions, investigations, and audit events."""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


GENESIS_HASH = "0" * 64
SUPPORTED_SCHEMA_VERSION = 1


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _timestamp(value: str | datetime | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if isinstance(value, datetime):
        result = value
    else:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        result = result.replace(tzinfo=timezone.utc)
    return result.astimezone(timezone.utc)


def _user_dict(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "username": row["username"],
        "display_name": row["display_name"],
        "role": row["role"],
        "is_active": bool(row["is_active"]),
        "failed_login_attempts": int(row.get("failed_login_attempts", 0)),
        "locked_until": row.get("locked_until").isoformat() if row.get("locked_until") else None,
        "last_login_at": row.get("last_login_at").isoformat() if row.get("last_login_at") else None,
        "created_at": row["created_at"].isoformat(),
        "updated_at": row["updated_at"].isoformat(),
    }


def _case_dict(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "title": row["title"],
        "status": row["status"],
        "risk_score": int(row["risk_score"]),
        "transaction_ids": list(row["transaction_ids"] or []),
        "notes": row["notes"],
        "created_by": str(row["created_by"]),
        "created_by_username": row.get("created_by_username"),
        "updated_by": str(row["updated_by"]),
        "updated_by_username": row.get("updated_by_username"),
        "revision": int(row["revision"]),
        "created_at": row["created_at"].isoformat(),
        "updated_at": row["updated_at"].isoformat(),
    }


class PostgresStore:
    """Small synchronous PostgreSQL repository; one short connection per operation."""

    def __init__(self, database_url: str, connect_timeout: int = 5) -> None:
        if not database_url.startswith(("postgresql://", "postgres://")):
            raise ValueError("DATABASE_URL must use PostgreSQL (postgresql://).")
        self.database_url = database_url
        self.connect_timeout = connect_timeout

    @contextmanager
    def connect(self) -> Iterator[psycopg.Connection]:
        connection = psycopg.connect(
            self.database_url,
            connect_timeout=self.connect_timeout,
            row_factory=dict_row,
        )
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        migration_path = Path(__file__).resolve().parents[2] / "migrations" / "001_identity_and_investigations.sql"
        if not migration_path.is_file():
            raise RuntimeError("PostgreSQL migration file is missing from the application image.")
        migration = migration_path.read_text(encoding="utf-8")
        with self.connect() as connection:
            for statement in migration.split(";"):
                if statement.strip():
                    connection.execute(statement, prepare=False)
            row = connection.execute(
                "SELECT COALESCE(MAX(version), 0) AS version FROM frail_schema_migrations"
            ).fetchone()
            version = int(row["version"])
            if version > SUPPORTED_SCHEMA_VERSION:
                raise RuntimeError(
                    f"PostgreSQL schema version {version} is newer than supported "
                    f"version {SUPPORTED_SCHEMA_VERSION}."
                )
            if version != SUPPORTED_SCHEMA_VERSION:
                raise RuntimeError("PostgreSQL migrations did not reach the required schema version.")

    def check_ready(self) -> dict[str, Any]:
        try:
            with self.connect() as connection:
                row = connection.execute(
                    "SELECT COALESCE(MAX(version), 0) AS version FROM frail_schema_migrations"
                ).fetchone()
                users = connection.execute(
                    "SELECT COUNT(*) AS count FROM frail_users WHERE is_active = TRUE AND role = 'admin'"
                ).fetchone()
            version = int(row["version"])
            admins = int(users["count"])
            return {
                "ready": version == SUPPORTED_SCHEMA_VERSION and admins > 0,
                "schema_version": version,
                "required_schema_version": SUPPORTED_SCHEMA_VERSION,
                "active_admins": admins,
                "bootstrap_required": admins == 0,
            }
        except psycopg.Error:
            return {
                "ready": False,
                "schema_version": None,
                "required_schema_version": SUPPORTED_SCHEMA_VERSION,
                "active_admins": 0,
                "bootstrap_required": True,
            }

    def create_user(
        self,
        *,
        username: str,
        display_name: str,
        password_hash: str,
        role: str,
        actor_id: str | None = None,
        actor_username: str = "bootstrap",
    ) -> dict[str, Any]:
        normalized_username = username.strip().lower()
        normalized_display_name = display_name.strip()
        if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{2,63}", normalized_username):
            raise ValueError("Username must be 3-64 characters and use letters, digits, dot, underscore, or hyphen.")
        if not 1 <= len(normalized_display_name) <= 120:
            raise ValueError("Display name must contain between 1 and 120 characters.")
        if role not in {"admin", "investigator", "analyst", "viewer"}:
            raise ValueError("Role must be admin, investigator, analyst, or viewer.")
        if not password_hash:
            raise ValueError("A password hash is required.")
        user_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        try:
            with self.connect() as connection:
                row = connection.execute(
                    """INSERT INTO frail_users
                       (id, username, display_name, password_hash, role, created_at, updated_at)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)
                       RETURNING id, username, display_name, role, is_active,
                                 failed_login_attempts, locked_until, last_login_at,
                                 created_at, updated_at""",
                    (user_id, normalized_username, normalized_display_name, password_hash, role, now, now),
                ).fetchone()
                self._audit(
                    connection, actor_id=actor_id, actor_username=actor_username,
                    action="user.created", entity_type="user", entity_id=user_id,
                    details={"username": normalized_username, "role": role},
                )
            return _user_dict(row)
        except psycopg.errors.UniqueViolation as exc:
            raise ValueError("A user with that username already exists.") from exc

    def get_user_by_username(self, username: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                """SELECT id, username, display_name, password_hash, role, is_active,
                          failed_login_attempts, locked_until, last_login_at, created_at, updated_at
                   FROM frail_users WHERE username = %s""",
                (username.lower(),),
            ).fetchone()
        return dict(row) if row else None

    def record_login_failure(self, user_id: str) -> bool:
        with self.connect() as connection:
            row = connection.execute(
                """UPDATE frail_users
                   SET failed_login_attempts =
                         CASE WHEN failed_login_attempts + 1 >= 5
                              THEN 0 ELSE failed_login_attempts + 1 END,
                       locked_until =
                         CASE WHEN failed_login_attempts + 1 >= 5
                              THEN now() + interval '15 minutes' ELSE locked_until END,
                       updated_at = now()
                   WHERE id = %s
                   RETURNING username, locked_until""",
                (user_id,),
            ).fetchone()
            if row:
                locked = bool(
                    row["locked_until"]
                    and row["locked_until"] > datetime.now(timezone.utc)
                )
                self._audit(
                    connection,
                    actor_id=user_id,
                    actor_username=row["username"],
                    action="auth.login.locked" if locked else "auth.login.failed",
                    entity_type="user",
                    entity_id=user_id,
                    details={"locked": locked},
                )
            else:
                locked = False
        return locked

    def record_login_success(self, user_id: str) -> None:
        with self.connect() as connection:
            connection.execute(
                """UPDATE frail_users
                   SET failed_login_attempts = 0, locked_until = NULL,
                       last_login_at = now(), updated_at = now()
                   WHERE id = %s AND is_active = TRUE""",
                (user_id,),
            )

    def create_session(
        self,
        *,
        user_id: str,
        session_token: str,
        csrf_token: str,
        ttl_seconds: int,
        ip_address: str | None,
        user_agent: str | None,
    ) -> None:
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)
        with self.connect() as connection:
            connection.execute(
                """DELETE FROM frail_sessions
                   WHERE expires_at <= now()
                      OR revoked_at < now() - interval '30 days'"""
            )
            connection.execute(
                """INSERT INTO frail_sessions
                   (id, user_id, token_hash, csrf_hash, expires_at, ip_address, user_agent)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                (
                    str(uuid.uuid4()), user_id, token_digest(session_token),
                    token_digest(csrf_token), expires_at,
                    (ip_address or "")[:64] or None, (user_agent or "")[:512] or None,
                ),
            )
            self._audit(
                connection, actor_id=user_id, actor_username=self._username_for_id(connection, user_id),
                action="auth.session.created", entity_type="session", entity_id=token_digest(session_token),
                details={"expires_at": expires_at.isoformat()},
            )

    @staticmethod
    def _username_for_id(connection: psycopg.Connection, user_id: str) -> str:
        row = connection.execute(
            "SELECT username FROM frail_users WHERE id = %s", (user_id,)
        ).fetchone()
        return row["username"] if row else "unknown"

    def get_session_user(self, session_token: str | None) -> dict[str, Any] | None:
        if not session_token:
            return None
        with self.connect() as connection:
            row = connection.execute(
                """SELECT u.id, u.username, u.display_name, u.role, u.is_active,
                          u.created_at, u.updated_at, s.expires_at
                   FROM frail_sessions s
                   JOIN frail_users u ON u.id = s.user_id
                   WHERE s.token_hash = %s AND s.revoked_at IS NULL
                     AND s.expires_at > now() AND u.is_active = TRUE""",
                (token_digest(session_token),),
            ).fetchone()
        if not row:
            return None
        return {
            "id": str(row["id"]),
            "username": row["username"],
            "display_name": row["display_name"],
            "role": row["role"],
            "is_active": bool(row["is_active"]),
            "expires_at": row["expires_at"].isoformat(),
        }

    def verify_csrf(self, session_token: str | None, csrf_token: str | None) -> bool:
        if not session_token or not csrf_token:
            return False
        with self.connect() as connection:
            row = connection.execute(
                """SELECT 1 FROM frail_sessions
                   WHERE token_hash = %s AND csrf_hash = %s
                     AND revoked_at IS NULL AND expires_at > now()""",
                (token_digest(session_token), token_digest(csrf_token)),
            ).fetchone()
        return row is not None

    def revoke_session(self, session_token: str, user_id: str) -> None:
        with self.connect() as connection:
            username = self._username_for_id(connection, user_id)
            row = connection.execute(
                """UPDATE frail_sessions SET revoked_at = now()
                   WHERE token_hash = %s AND user_id = %s AND revoked_at IS NULL
                   RETURNING id""",
                (token_digest(session_token), user_id),
            ).fetchone()
            if row:
                self._audit(
                    connection, actor_id=user_id, actor_username=username,
                    action="auth.session.revoked", entity_type="session", entity_id=str(row["id"]),
                    details={},
                )

    def change_password(
        self, *, user_id: str, new_password_hash: str, current_session_token: str
    ) -> None:
        with self.connect() as connection:
            connection.execute(
                "SELECT pg_advisory_xact_lock(7744, 2)"
            )
            current = connection.execute(
                """SELECT id FROM frail_sessions
                   WHERE token_hash = %s AND user_id = %s
                     AND revoked_at IS NULL AND expires_at > now()
                   FOR UPDATE""",
                (token_digest(current_session_token), user_id),
            ).fetchone()
            if not current:
                raise ValueError("The current session has expired. Sign in again.")
            username = self._username_for_id(connection, user_id)
            connection.execute(
                """UPDATE frail_users
                   SET password_hash = %s, failed_login_attempts = 0,
                       locked_until = NULL, updated_at = now()
                   WHERE id = %s""",
                (new_password_hash, user_id),
            )
            connection.execute(
                """UPDATE frail_sessions SET revoked_at = now()
                   WHERE user_id = %s AND id <> %s AND revoked_at IS NULL""",
                (user_id, current["id"]),
            )
            self._audit(
                connection, actor_id=user_id, actor_username=username,
                action="auth.password.changed", entity_type="user", entity_id=user_id,
                details={"other_sessions_revoked": True},
            )

    def list_users(self) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                """SELECT id, username, display_name, role, is_active,
                          failed_login_attempts, locked_until, last_login_at, created_at, updated_at
                   FROM frail_users ORDER BY username LIMIT 1000"""
            ).fetchall()
        return [_user_dict(row) for row in rows]

    def update_user(
        self, *,
        user_id: str,
        role: str | None,
        is_active: bool | None,
        actor_id: str,
        actor_username: str,
    ) -> dict[str, Any] | None:
        with self.connect() as connection:
            connection.execute("SELECT pg_advisory_xact_lock(7744, 1)")
            current = connection.execute(
                "SELECT id, username, role, is_active FROM frail_users WHERE id = %s FOR UPDATE",
                (user_id,),
            ).fetchone()
            if not current:
                return None
            next_role = role if role is not None else current["role"]
            next_active = is_active if is_active is not None else current["is_active"]
            was_active_admin = current["role"] == "admin" and current["is_active"]
            remains_active_admin = next_role == "admin" and next_active
            if was_active_admin and not remains_active_admin:
                admins = connection.execute(
                    """SELECT COUNT(*) AS count FROM frail_users
                       WHERE role = 'admin' AND is_active = TRUE AND id <> %s""",
                    (user_id,),
                ).fetchone()
                if int(admins["count"]) == 0:
                    raise ValueError("The last active administrator cannot be demoted or deactivated.")
            if not next_active or next_role != current["role"]:
                connection.execute(
                    """UPDATE frail_sessions SET revoked_at = now()
                       WHERE user_id = %s AND revoked_at IS NULL""",
                    (user_id,),
                )
            row = connection.execute(
                """UPDATE frail_users SET role = %s, is_active = %s, updated_at = now()
                   WHERE id = %s
                   RETURNING id, username, display_name, role, is_active,
                             failed_login_attempts, locked_until, last_login_at, created_at, updated_at""",
                (next_role, next_active, user_id),
            ).fetchone()
            self._audit(
                connection, actor_id=actor_id, actor_username=actor_username,
                action="user.updated", entity_type="user", entity_id=user_id,
                details={"role": next_role, "is_active": next_active},
            )
        return _user_dict(row)

    def create_case(
        self, *,
        title: str,
        transaction_ids: list[str],
        risk_score: int,
        notes: str,
        actor: dict[str, Any],
        case_id: str | None = None,
        created_at: str | datetime | None = None,
    ) -> dict[str, Any]:
        identifier = case_id or str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        created = _timestamp(created_at) if created_at is not None else now
        with self.connect() as connection:
            connection.execute(
                """INSERT INTO frail_cases
                   (id, title, status, risk_score, transaction_ids, notes,
                    created_by, updated_by, created_at, updated_at)
                   VALUES (%s, %s, 'open', %s, %s, %s, %s, %s, %s, %s)""",
                (
                    identifier, title, risk_score, Jsonb(transaction_ids), notes,
                    actor["id"], actor["id"], created, now,
                ),
            )
            self._audit(
                connection, actor_id=actor["id"], actor_username=actor["username"],
                action="case.created", entity_type="case", entity_id=identifier,
                details={"transaction_count": len(transaction_ids), "risk_score": risk_score},
            )
        return self.get_case(identifier) or {}

    def migrate_legacy_cases(self, legacy_cases: list[dict[str, Any]]) -> int:
        """Copy pre-existing SQLite cases once; their original IDs and transaction links survive."""
        if not legacy_cases:
            return 0
        with self.connect() as connection:
            admin = connection.execute(
                """SELECT id, username FROM frail_users
                   WHERE role = 'admin' AND is_active = TRUE
                   ORDER BY created_at ASC LIMIT 1"""
            ).fetchone()
            if not admin:
                raise RuntimeError(
                    "Legacy investigation cases exist. Bootstrap an active PostgreSQL administrator "
                    "with scripts/manage_user.py before starting the production application."
                )
            migrated = 0
            for case in legacy_cases:
                case_id = str(case["id"])
                inserted = connection.execute(
                    """INSERT INTO frail_cases
                       (id, title, status, risk_score, transaction_ids, notes,
                        created_by, updated_by, created_at, updated_at)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                       ON CONFLICT (id) DO NOTHING
                       RETURNING id""",
                    (
                        case_id, case["title"], case["status"], int(case["risk_score"]),
                        Jsonb(list(case.get("transaction_ids") or [])), case.get("notes", ""),
                        admin["id"], admin["id"], _timestamp(case["created_at"]),
                        _timestamp(case["updated_at"]),
                    ),
                ).fetchone()
                if inserted:
                    migrated += 1
                    self._audit(
                        connection, actor_id=str(admin["id"]), actor_username=admin["username"],
                        action="case.migrated", entity_type="case", entity_id=case_id,
                        details={"source": "legacy_sqlite", "transaction_count": len(case.get("transaction_ids") or [])},
                    )
            return migrated

    def get_case(self, case_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                """SELECT c.*, creator.username AS created_by_username,
                          updater.username AS updated_by_username
                   FROM frail_cases c
                   JOIN frail_users creator ON creator.id = c.created_by
                   JOIN frail_users updater ON updater.id = c.updated_by
                   WHERE c.id = %s""",
                (case_id,),
            ).fetchone()
        return _case_dict(row) if row else None

    def list_cases(self) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                """SELECT c.*, creator.username AS created_by_username,
                          updater.username AS updated_by_username
                   FROM frail_cases c
                   JOIN frail_users creator ON creator.id = c.created_by
                   JOIN frail_users updater ON updater.id = c.updated_by
                   ORDER BY c.updated_at DESC LIMIT 500"""
            ).fetchall()
        return [_case_dict(row) for row in rows]

    def update_case(
        self, *,
        case_id: str,
        status: str | None,
        notes: str | None,
        actor: dict[str, Any],
    ) -> dict[str, Any] | None:
        with self.connect() as connection:
            current = connection.execute(
                "SELECT * FROM frail_cases WHERE id = %s FOR UPDATE", (case_id,)
            ).fetchone()
            if not current:
                return None
            next_status = status if status is not None else current["status"]
            next_notes = notes if notes is not None else current["notes"]
            row = connection.execute(
                """UPDATE frail_cases
                   SET status = %s, notes = %s, updated_by = %s,
                       revision = revision + 1, updated_at = now()
                   WHERE id = %s
                   RETURNING id""",
                (next_status, next_notes, actor["id"], case_id),
            ).fetchone()
            self._audit(
                connection, actor_id=actor["id"], actor_username=actor["username"],
                action="case.updated", entity_type="case", entity_id=case_id,
                details={"status": next_status, "revision": int(current["revision"]) + 1},
            )
        return self.get_case(row["id"])

    def list_audit(self, limit: int = 100) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                """SELECT event_id, actor_username, action, entity_type, entity_id,
                          details, occurred_at, previous_hash, event_hash
                   FROM frail_audit_events ORDER BY sequence_id DESC LIMIT %s""",
                (limit,),
            ).fetchall()
        return [
            {
                "id": str(row["event_id"]), "actor": row["actor_username"],
                "action": row["action"], "entity_type": row["entity_type"],
                "entity_id": row["entity_id"], "detail": row["details"],
                "created_at": row["occurred_at"].isoformat(),
                "previous_hash": row["previous_hash"], "event_hash": row["event_hash"],
            }
            for row in rows
        ]

    def verify_audit_chain(self) -> dict[str, Any]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM frail_audit_events ORDER BY sequence_id ASC"
            ).fetchall()
        previous_hash = GENESIS_HASH
        invalid_event_id = None
        for row in rows:
            expected = self._audit_digest(
                event_id=str(row["event_id"]),
                actor_id=str(row["actor_id"]) if row["actor_id"] else None,
                actor_username=row["actor_username"],
                action=row["action"],
                entity_type=row["entity_type"],
                entity_id=row["entity_id"],
                details=row["details"],
                occurred_at=row["occurred_at"],
                previous_hash=previous_hash,
            )
            if invalid_event_id is None and (
                row["previous_hash"] != previous_hash or row["event_hash"] != expected
            ):
                invalid_event_id = str(row["event_id"])
            previous_hash = row["event_hash"]
        with self.connect() as connection:
            head = connection.execute(
                "SELECT terminal_hash FROM frail_audit_head WHERE singleton = TRUE"
            ).fetchone()
        if head and head["terminal_hash"] != previous_hash and invalid_event_id is None:
            invalid_event_id = "audit-head"
        return {
            "valid": invalid_event_id is None,
            "events_checked": len(rows),
            "first_invalid_event_id": invalid_event_id,
            "terminal_hash": previous_hash,
            "genesis_hash": GENESIS_HASH,
            "algorithm": "SHA-256",
            "externally_anchored": False,
            "storage": "postgresql",
        }

    @staticmethod
    def _audit_digest(
        *,
        event_id: str,
        actor_id: str | None,
        actor_username: str,
        action: str,
        entity_type: str,
        entity_id: str,
        details: dict[str, Any],
        occurred_at: datetime,
        previous_hash: str,
    ) -> str:
        canonical = json.dumps(
            {
                "version": 1, "id": event_id, "actor_id": actor_id, "actor": actor_username,
                "action": action, "entity_type": entity_type, "entity_id": entity_id,
                "details": details, "occurred_at": occurred_at.isoformat(),
                "previous_hash": previous_hash,
            },
            separators=(",", ":"), sort_keys=True, default=str,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @classmethod
    def _audit(
        cls,
        connection: psycopg.Connection,
        *,
        actor_id: str | None,
        actor_username: str,
        action: str,
        entity_type: str,
        entity_id: str,
        details: dict[str, Any],
    ) -> None:
        head = connection.execute(
            "SELECT terminal_hash FROM frail_audit_head WHERE singleton = TRUE FOR UPDATE"
        ).fetchone()
        previous_hash = head["terminal_hash"] if head else GENESIS_HASH
        event_id = str(uuid.uuid4())
        occurred_at = datetime.now(timezone.utc)
        event_hash = cls._audit_digest(
            event_id=event_id, actor_id=actor_id, actor_username=actor_username,
            action=action, entity_type=entity_type, entity_id=entity_id,
            details=details, occurred_at=occurred_at, previous_hash=previous_hash,
        )
        connection.execute(
            """INSERT INTO frail_audit_events
               (event_id, actor_id, actor_username, action, entity_type, entity_id,
                details, occurred_at, previous_hash, event_hash)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (
                event_id, actor_id, actor_username, action, entity_type, entity_id,
                Jsonb(details), occurred_at, previous_hash, event_hash,
            ),
        )
        connection.execute(
            """INSERT INTO frail_audit_head(singleton, terminal_hash)
               VALUES (TRUE, %s)
               ON CONFLICT (singleton) DO UPDATE SET terminal_hash = EXCLUDED.terminal_hash""",
            (event_hash,),
        )
