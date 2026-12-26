"""Safe SQLite backup, verification, and restore operations."""
from __future__ import annotations

import hashlib
import os
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .database import Database, SCHEMA_VERSION


def verify_database(path: str | Path) -> dict[str, Any]:
    """Return a structural and audit-integrity report for an existing database."""
    database_path = Path(path).expanduser().resolve()
    if not database_path.is_file():
        raise FileNotFoundError(f"Database file does not exist: {database_path}")
    try:
        report = Database(str(database_path)).integrity_report()
    except sqlite3.DatabaseError as exc:
        raise ValueError("File is not a readable FRAIL SQLite database.") from exc
    digest = hashlib.sha256()
    with database_path.open("rb") as database_file:
        for chunk in iter(lambda: database_file.read(1024 * 1024), b""):
            digest.update(chunk)
    report["path"] = str(database_path)
    report["sha256"] = digest.hexdigest()
    report["valid"] = (
        report["integrity_ok"]
        and report["foreign_key_errors"] == 0
        and report["schema_supported"]
        and report["audit_chain"]["valid"]
    )
    return report


def backup_database(source: str | Path, destination: str | Path) -> dict[str, Any]:
    """Create and verify a consistent online backup of a FRAIL SQLite database."""
    source_path = Path(source).expanduser().resolve()
    if not source_path.is_file():
        raise FileNotFoundError(f"Database file does not exist: {source_path}")
    try:
        readiness = Database(str(source_path)).check_ready()
    except sqlite3.DatabaseError as exc:
        raise ValueError("Source is not a readable FRAIL SQLite database.") from exc
    if not readiness["ready"]:
        raise RuntimeError(f"Source database is not ready: {readiness}")
    try:
        return Database(str(source_path)).backup_to(destination)
    except sqlite3.DatabaseError as exc:
        raise RuntimeError("SQLite could not create or verify the requested backup.") from exc


def _unique_safety_path(target: Path) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    candidate = target.with_name(f"{target.name}.pre-restore-{stamp}.sqlite3")
    suffix = 1
    while candidate.exists():
        candidate = target.with_name(
            f"{target.name}.pre-restore-{stamp}-{suffix}.sqlite3"
        )
        suffix += 1
    return candidate


def restore_database(
    source: str | Path,
    target: str | Path,
    *,
    replace: bool = False,
    allow_invalid_audit: bool = False,
) -> dict[str, Any]:
    """Restore a verified backup atomically, preserving a pre-restore safety copy."""
    source_path = Path(source).expanduser().resolve()
    target_path = Path(target).expanduser().resolve()
    if source_path == target_path:
        raise ValueError("Restore source and target must be different files.")
    if not source_path.is_file():
        raise FileNotFoundError(f"Backup file does not exist: {source_path}")

    source_report = verify_database(source_path)
    if not source_report["integrity_ok"] or source_report["foreign_key_errors"]:
        raise RuntimeError("Backup failed SQLite integrity or foreign-key verification.")
    if not source_report["schema_supported"] or source_report["schema_version"] != SCHEMA_VERSION:
        raise RuntimeError("Backup schema version is not supported by this application.")
    if not source_report["audit_chain"]["valid"] and not allow_invalid_audit:
        raise RuntimeError(
            "Backup audit chain is invalid. Use the explicit forensic override only "
            "when restoring for investigation, not normal service."
        )
    if target_path.exists() and not replace:
        raise FileExistsError(
            f"Target already exists: {target_path}. Pass replace=True after reviewing it."
        )

    target_path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary_name = tempfile.mkstemp(
        prefix=f".{target_path.name}.restore-",
        suffix=".sqlite3",
        dir=target_path.parent,
    )
    os.close(handle)
    temporary_path = Path(temporary_name)
    safety_backup: str | None = None

    try:
        source_connection = sqlite3.connect(str(source_path), timeout=10)
        temporary_connection = sqlite3.connect(str(temporary_path), timeout=10)
        try:
            source_connection.backup(temporary_connection)
            temporary_connection.commit()
        finally:
            temporary_connection.close()
            source_connection.close()

        staged_report = verify_database(temporary_path)
        staged_is_physically_valid = (
            staged_report["integrity_ok"]
            and staged_report["foreign_key_errors"] == 0
            and staged_report["schema_supported"]
        )
        if not staged_is_physically_valid:
            raise RuntimeError("Staged restore copy failed physical/schema verification.")
        if not staged_report["audit_chain"]["valid"] and not allow_invalid_audit:
            raise RuntimeError("Staged restore copy has an invalid audit chain.")

        if target_path.exists():
            # The service must be stopped by the operator before a restore. Checkpoint
            # the current WAL and preserve the pre-restore database before replacement.
            try:
                with sqlite3.connect(str(target_path), timeout=10) as existing:
                    checkpoint = existing.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
                    if checkpoint is not None and int(checkpoint[0]) != 0:
                        raise RuntimeError("Target database is busy; stop FRAIL before restoring.")
            except sqlite3.DatabaseError as exc:
                raise RuntimeError(
                    "Could not safely checkpoint the target. Stop FRAIL and inspect the database."
                ) from exc
            safety_path = _unique_safety_path(target_path)
            try:
                Database(str(target_path)).backup_to(safety_path)
            except (OSError, sqlite3.DatabaseError, RuntimeError) as exc:
                raise RuntimeError(
                    "Could not create the pre-restore safety backup; target was not replaced."
                ) from exc
            safety_backup = str(safety_path)

            Path(f"{target_path}-wal").unlink(missing_ok=True)
            Path(f"{target_path}-shm").unlink(missing_ok=True)

        if target_path.exists() and not replace:
            raise FileExistsError(
                f"Target appeared during restore: {target_path}. No replacement was made."
            )
        os.replace(temporary_path, target_path)
        try:
            target_path.chmod(0o600)
        except OSError:
            # Windows ACLs are managed by the operator; chmod is best-effort there.
            pass

        restored_report = verify_database(target_path)
        if not restored_report["integrity_ok"] or not restored_report["schema_supported"]:
            raise RuntimeError("Restored database failed post-replacement physical verification.")
        if not restored_report["audit_chain"]["valid"] and not allow_invalid_audit:
            raise RuntimeError("Restored database audit chain is invalid after replacement.")

        return {
            "restored": True,
            "source": str(source_path),
            "target": str(target_path),
            "safety_backup": safety_backup,
            "forensic_audit_override": bool(
                allow_invalid_audit and not restored_report["audit_chain"]["valid"]
            ),
            "verification": restored_report,
        }
    finally:
        temporary_path.unlink(missing_ok=True)
        Path(f"{temporary_path}-wal").unlink(missing_ok=True)
        Path(f"{temporary_path}-shm").unlink(missing_ok=True)
