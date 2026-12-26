from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.frail.database import Database, SCHEMA_VERSION
from src.frail.maintenance import backup_database, restore_database, verify_database


def create_database(path, count: int) -> Database:
    database = Database(str(path))
    database.initialize()
    for index in range(count):
        database.insert_transaction(
            {
                "sender_account": f"ACC-SOURCE-{index}",
                "receiver_account": f"ACC-TARGET-{index}",
                "amount": 1250 + index,
                "currency": "INR",
                "occurred_at": datetime.now(timezone.utc).isoformat(),
                "channel": "UPI",
                "counterparty": "synthetic fixture",
                "metadata": {},
            }
        )
    return database


def test_initialize_records_schema_version_and_readiness(tmp_path):
    database = create_database(tmp_path / "ready.sqlite3", 1)

    assert database.check_ready() == {
        "ready": True,
        "schema_version": SCHEMA_VERSION,
        "required_schema_version": SCHEMA_VERSION,
        "missing_tables": [],
    }


def test_readiness_reports_an_uninitialized_database(tmp_path):
    report = Database(str(tmp_path / "not-initialized.sqlite3")).check_ready()

    assert report["ready"] is False
    assert report["schema_version"] == 0
    assert set(report["missing_tables"]) == {"transactions", "cases", "audit_log"}


def test_initialize_refuses_a_database_from_a_newer_application_version(tmp_path):
    database = create_database(tmp_path / "future.sqlite3", 0)
    with database.connect() as connection:
        connection.execute("PRAGMA user_version = 999")

    with pytest.raises(RuntimeError, match="newer than supported"):
        database.initialize()


def test_online_backup_contains_a_consistent_database_and_audit_chain(tmp_path):
    source_path = tmp_path / "source.sqlite3"
    backup_path = tmp_path / "backups" / "frail-backup.sqlite3"
    create_database(source_path, 3)

    result = backup_database(source_path, backup_path)
    backup = Database(str(backup_path))

    assert result["integrity_ok"] is True
    assert result["schema_supported"] is True
    assert result["audit_chain"]["valid"] is True
    assert result["size_bytes"] > 0
    assert len(result["sha256"]) == 64
    verified = verify_database(backup_path)
    assert verified["sha256"] == result["sha256"]
    assert verified["valid"] is True
    if __import__("os").name == "posix":
        assert backup_path.stat().st_mode & 0o077 == 0
    assert backup.count_transactions() == 3


def test_backup_refuses_to_overwrite_existing_output(tmp_path):
    source_path = tmp_path / "source.sqlite3"
    source = create_database(source_path, 1)
    destination = tmp_path / "existing.sqlite3"
    destination.write_bytes(b"keep this file")

    with pytest.raises(FileExistsError):
        source.backup_to(destination)

    assert destination.read_bytes() == b"keep this file"


def test_restore_requires_explicit_replace_and_preserves_safety_copy(tmp_path):
    source_path = tmp_path / "source.sqlite3"
    backup_path = tmp_path / "source-backup.sqlite3"
    target_path = tmp_path / "target.sqlite3"

    source = create_database(source_path, 2)
    source.backup_to(backup_path)
    create_database(target_path, 1)

    with pytest.raises(FileExistsError, match="Pass replace=True"):
        restore_database(backup_path, target_path)

    result = restore_database(backup_path, target_path, replace=True)
    assert result["restored"] is True
    assert result["safety_backup"] is not None
    assert Database(str(target_path)).count_transactions() == 2
    assert Database(result["safety_backup"]).count_transactions() == 1
    assert verify_database(target_path)["valid"] is True


def test_restore_rejects_invalid_audit_chain_without_forensic_override(tmp_path):
    original_path = tmp_path / "original.sqlite3"
    backup_path = tmp_path / "tampered-backup.sqlite3"
    target_path = tmp_path / "restored.sqlite3"
    database = create_database(original_path, 1)
    database.backup_to(backup_path)

    tampered = Database(str(backup_path))
    with tampered.connect() as connection:
        connection.execute(
            "UPDATE audit_log SET detail_json = ?",
            ('{"amount":999999,"currency":"INR"}',),
        )

    report = verify_database(backup_path)
    assert report["integrity_ok"] is True
    assert report["audit_chain"]["valid"] is False

    with pytest.raises(RuntimeError, match="audit chain is invalid"):
        restore_database(backup_path, target_path)

    forensic = restore_database(
        backup_path, target_path, allow_invalid_audit=True
    )
    assert forensic["restored"] is True
    assert forensic["forensic_audit_override"] is True
    assert forensic["verification"]["audit_chain"]["valid"] is False
