"""SQLite persistence with parameterized queries and bounded transactions."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


SCHEMA_VERSION = 1


class Database:
    def __init__(self, database_path: str) -> None:
        self.database_path = database_path

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.connect() as connection:
            current_version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            if current_version > SCHEMA_VERSION:
                raise RuntimeError(
                    f"Database schema version {current_version} is newer than supported "
                    f"version {SCHEMA_VERSION}."
                )
            connection.executescript(
                """
                PRAGMA journal_mode = WAL;
                CREATE TABLE IF NOT EXISTS transactions (
                    id TEXT PRIMARY KEY,
                    sender_account TEXT NOT NULL,
                    receiver_account TEXT NOT NULL,
                    amount REAL NOT NULL CHECK(amount > 0),
                    currency TEXT NOT NULL,
                    occurred_at TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    counterparty TEXT NOT NULL DEFAULT '',
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_transactions_occurred_at
                    ON transactions(occurred_at DESC);
                CREATE INDEX IF NOT EXISTS idx_transactions_sender
                    ON transactions(sender_account, occurred_at DESC);
                CREATE INDEX IF NOT EXISTS idx_transactions_receiver
                    ON transactions(receiver_account, occurred_at DESC);
                CREATE TABLE IF NOT EXISTS cases (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('open', 'investigating', 'closed')),
                    risk_score INTEGER NOT NULL CHECK(risk_score BETWEEN 0 AND 100),
                    transaction_ids_json TEXT NOT NULL,
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_cases_status ON cases(status, updated_at DESC);
                CREATE TABLE IF NOT EXISTS audit_log (
                    id TEXT PRIMARY KEY,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    entity_type TEXT NOT NULL,
                    entity_id TEXT NOT NULL,
                    detail_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    previous_hash TEXT NOT NULL DEFAULT '',
                    event_hash TEXT NOT NULL DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS idx_audit_created_at ON audit_log(created_at DESC);
                """
            )
            columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(audit_log)").fetchall()
            }
            if "previous_hash" not in columns:
                connection.execute("ALTER TABLE audit_log ADD COLUMN previous_hash TEXT NOT NULL DEFAULT ''")
            if "event_hash" not in columns:
                connection.execute("ALTER TABLE audit_log ADD COLUMN event_hash TEXT NOT NULL DEFAULT ''")
            self._backfill_legacy_audit_chain(connection)
            connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def check_ready(self) -> dict[str, Any]:
        """Check that SQLite responds and the application schema is initialized."""
        try:
            with self.connect() as connection:
                connection.execute("SELECT 1").fetchone()
                version = int(connection.execute("PRAGMA user_version").fetchone()[0])
                tables = {
                    row["name"]
                    for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'table'"
                    ).fetchall()
                }
            missing = sorted({"transactions", "cases", "audit_log"} - tables)
            ready = version == SCHEMA_VERSION and not missing
            return {
                "ready": ready,
                "schema_version": version,
                "required_schema_version": SCHEMA_VERSION,
                "missing_tables": missing,
            }
        except sqlite3.Error:
            return {
                "ready": False,
                "schema_version": None,
                "required_schema_version": SCHEMA_VERSION,
                "missing_tables": [],
            }

    def integrity_report(self) -> dict[str, Any]:
        """Inspect physical SQLite integrity, foreign keys, schema, and audit continuity."""
        with self.connect() as connection:
            integrity_rows = connection.execute("PRAGMA integrity_check").fetchall()
            foreign_key_rows = connection.execute("PRAGMA foreign_key_check").fetchall()
            version = int(connection.execute("PRAGMA user_version").fetchone()[0])
        integrity_messages = [str(row[0]) for row in integrity_rows]
        audit_chain = self.verify_audit_chain()
        return {
            "integrity_ok": integrity_messages == ["ok"],
            "integrity_messages": integrity_messages,
            "foreign_key_errors": len(foreign_key_rows),
            "schema_version": version,
            "required_schema_version": SCHEMA_VERSION,
            "schema_supported": version == SCHEMA_VERSION,
            "audit_chain": audit_chain,
        }

    def backup_to(self, destination: str | Path) -> dict[str, Any]:
        """Create a consistent online SQLite backup without copying live WAL files."""
        if self.database_path == ":memory:":
            raise ValueError("An in-memory database cannot be backed up by path.")
        source_path = Path(self.database_path).expanduser().resolve()
        destination_path = Path(destination).expanduser().resolve()
        if source_path == destination_path:
            raise ValueError("Backup destination must differ from the source database.")
        destination_path.parent.mkdir(parents=True, exist_ok=True)
        destination_path.touch(exist_ok=False)
        try:
            destination_path.chmod(0o600)
        except OSError:
            # Windows ACLs are managed by the operator; chmod is best-effort there.
            pass
        try:
            with self.connect() as source:
                target = sqlite3.connect(str(destination_path), timeout=10)
                try:
                    source.backup(target)
                    target.commit()
                    result = target.execute("PRAGMA integrity_check").fetchone()
                    if result is None or result[0] != "ok":
                        raise RuntimeError("SQLite backup failed its integrity check.")
                finally:
                    target.close()
            report = Database(str(destination_path)).integrity_report()
            if not report["integrity_ok"]:
                raise RuntimeError("SQLite backup failed its post-copy integrity check.")
            digest = hashlib.sha256()
            with destination_path.open("rb") as backup_file:
                for chunk in iter(lambda: backup_file.read(1024 * 1024), b""):
                    digest.update(chunk)
            return {
                "destination": str(destination_path),
                "size_bytes": destination_path.stat().st_size,
                "sha256": digest.hexdigest(),
                **report,
            }
        except Exception:
            destination_path.unlink(missing_ok=True)
            Path(f"{destination_path}-wal").unlink(missing_ok=True)
            Path(f"{destination_path}-shm").unlink(missing_ok=True)
            raise

    def count_transactions(self) -> int:
        with self.connect() as connection:
            row = connection.execute("SELECT COUNT(*) AS count FROM transactions").fetchone()
            return int(row["count"])

    def insert_transaction(self, payload: dict[str, Any], actor: str = "analyst") -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        transaction_id = str(uuid.uuid4())
        values = (
            transaction_id,
            payload["sender_account"],
            payload["receiver_account"],
            float(payload["amount"]),
            payload["currency"],
            payload["occurred_at"],
            payload["channel"],
            payload.get("counterparty", ""),
            json.dumps(payload.get("metadata", {}), separators=(",", ":")),
            now,
        )
        with self.connect() as connection:
            connection.execute(
                """INSERT INTO transactions
                (id, sender_account, receiver_account, amount, currency, occurred_at,
                 channel, counterparty, metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                values,
            )
            self._audit(connection, actor, "transaction.created", "transaction", transaction_id,
                        {"amount": payload["amount"], "currency": payload["currency"]})
        return self.get_transaction(transaction_id) or {}

    def insert_transactions(self, payloads: list[dict[str, Any]], actor: str = "analyst") -> list[str]:
        now = datetime.now(timezone.utc).isoformat()
        ids = [str(uuid.uuid4()) for _ in payloads]
        rows = [
            (
                transaction_id, item["sender_account"], item["receiver_account"],
                float(item["amount"]), item["currency"], item["occurred_at"],
                item["channel"], item.get("counterparty", ""),
                json.dumps(item.get("metadata", {}), separators=(",", ":")), now,
            )
            for transaction_id, item in zip(ids, payloads, strict=True)
        ]
        with self.connect() as connection:
            connection.executemany(
                """INSERT INTO transactions
                (id, sender_account, receiver_account, amount, currency, occurred_at,
                 channel, counterparty, metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                rows,
            )
            for transaction_id, item in zip(ids, payloads, strict=True):
                self._audit(connection, actor, "transaction.created", "transaction", transaction_id,
                            {"amount": item["amount"], "currency": item["currency"]})
        return ids

    def get_transaction(self, transaction_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute("SELECT * FROM transactions WHERE id = ?", (transaction_id,)).fetchone()
        return self._transaction_dict(row) if row else None

    def list_transactions(self, limit: int = 1000) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM transactions ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [self._transaction_dict(row) for row in rows]

    def create_case(self, title: str, transaction_ids: list[str], risk_score: int, notes: str = "", actor: str = "analyst") -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        case_id = str(uuid.uuid4())
        with self.connect() as connection:
            connection.execute(
                """INSERT INTO cases
                (id, title, status, risk_score, transaction_ids_json, notes, created_at, updated_at)
                VALUES (?, ?, 'open', ?, ?, ?, ?, ?)""",
                (case_id, title, risk_score, json.dumps(transaction_ids), notes, now, now),
            )
            self._audit(connection, actor, "case.created", "case", case_id,
                        {"transaction_count": len(transaction_ids), "risk_score": risk_score})
        return self.get_case(case_id) or {}

    def get_case(self, case_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
        return self._case_dict(row) if row else None

    def list_cases(self) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute("SELECT * FROM cases ORDER BY updated_at DESC LIMIT 500").fetchall()
        return [self._case_dict(row) for row in rows]

    def update_case(self, case_id: str, status: str | None, notes: str | None, actor: str = "analyst") -> dict[str, Any] | None:
        current = self.get_case(case_id)
        if current is None:
            return None
        next_status = status if status is not None else current["status"]
        next_notes = notes if notes is not None else current["notes"]
        now = datetime.now(timezone.utc).isoformat()
        with self.connect() as connection:
            connection.execute(
                "UPDATE cases SET status = ?, notes = ?, updated_at = ? WHERE id = ?",
                (next_status, next_notes, now, case_id),
            )
            self._audit(connection, actor, "case.updated", "case", case_id,
                        {"status": next_status})
        return self.get_case(case_id)

    def list_audit(self, limit: int = 100) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM audit_log ORDER BY rowid DESC LIMIT ?", (limit,)
            ).fetchall()
        return [
            {
                "id": row["id"], "actor": row["actor"], "action": row["action"],
                "entity_type": row["entity_type"], "entity_id": row["entity_id"],
                "detail": json.loads(row["detail_json"]), "created_at": row["created_at"],
                "previous_hash": row["previous_hash"], "event_hash": row["event_hash"],
            }
            for row in rows
        ]

    def verify_audit_chain(self) -> dict[str, Any]:
        with self.connect() as connection:
            rows = connection.execute("SELECT * FROM audit_log ORDER BY rowid ASC").fetchall()
        expected_previous = "0" * 64
        first_invalid: str | None = None
        for row in rows:
            expected_hash = self._audit_digest(
                event_id=row["id"], actor=row["actor"], action=row["action"],
                entity_type=row["entity_type"], entity_id=row["entity_id"],
                detail_json=row["detail_json"], created_at=row["created_at"],
                previous_hash=expected_previous,
            )
            if first_invalid is None and (
                row["previous_hash"] != expected_previous or row["event_hash"] != expected_hash
            ):
                first_invalid = row["id"]
            expected_previous = row["event_hash"]
        return {
            "valid": first_invalid is None,
            "events_checked": len(rows),
            "first_invalid_event_id": first_invalid,
            "terminal_hash": expected_previous,
            "genesis_hash": "0" * 64,
            "algorithm": "SHA-256",
            "externally_anchored": False,
        }

    @staticmethod
    def _audit_digest(
        event_id: str, actor: str, action: str, entity_type: str,
        entity_id: str, detail_json: str, created_at: str, previous_hash: str,
    ) -> str:
        canonical = json.dumps(
            {
                "version": 1, "id": event_id, "actor": actor, "action": action,
                "entity_type": entity_type, "entity_id": entity_id,
                "detail_json": detail_json, "created_at": created_at,
                "previous_hash": previous_hash,
            },
            sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @classmethod
    def _backfill_legacy_audit_chain(cls, connection: sqlite3.Connection) -> None:
        rows = connection.execute("SELECT * FROM audit_log ORDER BY rowid ASC").fetchall()
        if not rows or any(row["event_hash"] or row["previous_hash"] for row in rows):
            return
        previous_hash = "0" * 64
        for row in rows:
            event_hash = cls._audit_digest(
                event_id=row["id"], actor=row["actor"], action=row["action"],
                entity_type=row["entity_type"], entity_id=row["entity_id"],
                detail_json=row["detail_json"], created_at=row["created_at"],
                previous_hash=previous_hash,
            )
            connection.execute(
                "UPDATE audit_log SET previous_hash = ?, event_hash = ? WHERE id = ?",
                (previous_hash, event_hash, row["id"]),
            )
            previous_hash = event_hash

    @classmethod
    def _audit(cls, connection: sqlite3.Connection, actor: str, action: str,
               entity_type: str, entity_id: str, detail: dict[str, Any]) -> None:
        latest = connection.execute(
            "SELECT event_hash FROM audit_log ORDER BY rowid DESC LIMIT 1"
        ).fetchone()
        previous_hash = latest["event_hash"] if latest else "0" * 64
        event_id = str(uuid.uuid4())
        detail_json = json.dumps(detail, separators=(",", ":"), sort_keys=True)
        created_at = datetime.now(timezone.utc).isoformat()
        event_hash = cls._audit_digest(
            event_id=event_id, actor=actor, action=action, entity_type=entity_type,
            entity_id=entity_id, detail_json=detail_json, created_at=created_at,
            previous_hash=previous_hash,
        )
        connection.execute(
            "INSERT INTO audit_log "
            "(id, actor, action, entity_type, entity_id, detail_json, created_at, previous_hash, event_hash) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (event_id, actor, action, entity_type, entity_id, detail_json,
             created_at, previous_hash, event_hash),
        )

    @staticmethod
    def _transaction_dict(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["metadata"] = json.loads(item.pop("metadata_json"))
        return item

    @staticmethod
    def _case_dict(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["transaction_ids"] = json.loads(item.pop("transaction_ids_json"))
        return item
