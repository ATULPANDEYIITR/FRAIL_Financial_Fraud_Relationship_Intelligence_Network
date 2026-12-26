"""Restore a verified FRAIL SQLite backup while preserving the current database."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.frail.maintenance import restore_database  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, help="verified backup file")
    parser.add_argument(
        "--target",
        default=os.getenv("DATABASE_PATH", "data/frail.sqlite3"),
        help="target database (defaults to DATABASE_PATH)",
    )
    parser.add_argument(
        "--replace",
        action="store_true",
        help="allow replacing an existing database after creating a safety backup",
    )
    parser.add_argument(
        "--confirm",
        help="must be the exact word RESTORE to perform the replacement",
    )
    parser.add_argument(
        "--allow-invalid-audit",
        action="store_true",
        help="forensic-only override; restores a physically valid DB with an invalid audit chain",
    )
    args = parser.parse_args()

    target_exists = Path(args.target).expanduser().exists()
    if target_exists and (not args.replace or args.confirm != "RESTORE"):
        parser.error(
            "Existing targets require both --replace and --confirm RESTORE. "
            "Stop every FRAIL process before continuing."
        )

    try:
        report = restore_database(
            args.source,
            args.target,
            replace=args.replace,
            allow_invalid_audit=args.allow_invalid_audit,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"RESTORE FAILED: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(report, indent=2, sort_keys=True))
    if args.allow_invalid_audit and not report["verification"]["audit_chain"]["valid"]:
        print("FORENSIC RESTORE: audit chain remains invalid; do not use as trusted evidence.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
