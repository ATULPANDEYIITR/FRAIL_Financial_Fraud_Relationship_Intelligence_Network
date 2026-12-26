"""Create an online SQLite backup of FRAIL's operational database."""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.frail.maintenance import backup_database  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database",
        default=os.getenv("DATABASE_PATH", "data/frail.sqlite3"),
        help="source SQLite database (defaults to DATABASE_PATH)",
    )
    parser.add_argument(
        "--output",
        help="backup destination; defaults to data/backups with a UTC timestamp",
    )
    args = parser.parse_args()

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = Path(args.output) if args.output else Path("data/backups") / f"frail-{stamp}.sqlite3"
    try:
        report = backup_database(args.database, output)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"BACKUP FAILED: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(report, indent=2, sort_keys=True))
    if not report["audit_chain"]["valid"]:
        print("WARNING: backup created, but the retained audit chain is invalid.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
