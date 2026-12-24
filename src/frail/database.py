"""SQLite persistence with parameterized queries and bounded transactions."""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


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
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_audit_created_at ON audit_log(created_at DESC);
                """
            )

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

    def create_case(self, title: str, transaction_ids: list[str], risk_score: int, notes: str = "") -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        case_id = str(uuid.uuid4())
        with self.connect() as connection:
            connection.execute(
                """INSERT INTO cases
                (id, title, status, risk_score, transaction_ids_json, notes, created_at, updated_at)
                VALUES (?, ?, 'open', ?, ?, ?, ?, ?)""",
                (case_id, title, risk_score, json.dumps(transaction_ids), notes, now, now),
            )
            self._audit(connection, "analyst", "case.created", "case", case_id,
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

    def update_case(self, case_id: str, status: str | None, notes: str | None) -> dict[str, Any] | None:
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
            self._audit(connection, "analyst", "case.updated", "case", case_id,
                        {"status": next_status})
        return self.get_case(case_id)

    def list_audit(self, limit: int = 100) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM audit_log ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [
            {
                "id": row["id"], "actor": row["actor"], "action": row["action"],
                "entity_type": row["entity_type"], "entity_id": row["entity_id"],
                "detail": json.loads(row["detail_json"]), "created_at": row["created_at"],
            }
            for row in rows
        ]

    @staticmethod
    def _audit(connection: sqlite3.Connection, actor: str, action: str,
               entity_type: str, entity_id: str, detail: dict[str, Any]) -> None:
        connection.execute(
            "INSERT INTO audit_log (id, actor, action, entity_type, entity_id, detail_json, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), actor, action, entity_type, entity_id,
             json.dumps(detail, separators=(",", ":")), datetime.now(timezone.utc).isoformat()),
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
