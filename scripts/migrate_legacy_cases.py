"""Copy legacy SQLite investigation cases into the PostgreSQL case store."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.frail.database import Database  # noqa: E402
from src.frail.postgres import PostgresStore  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database-url",
        default=os.getenv("DATABASE_URL", ""),
        help="PostgreSQL connection URL (defaults to DATABASE_URL)",
    )
    parser.add_argument(
        "--sqlite-path",
        default=os.getenv("DATABASE_PATH", "data/frail.sqlite3"),
        help="legacy SQLite database path (defaults to DATABASE_PATH)",
    )
    args = parser.parse_args()
    if not args.database_url:
        parser.error("DATABASE_URL or --database-url is required.")

    try:
        sqlite = Database(args.sqlite_path)
        sqlite.initialize()
        legacy_cases = sqlite.list_cases()
        postgres = PostgresStore(args.database_url)
        postgres.initialize()
        migrated = postgres.migrate_legacy_cases(legacy_cases)
        print(json.dumps({
            "source": str(Path(args.sqlite_path).expanduser()),
            "legacy_cases_found": len(legacy_cases),
            "cases_migrated": migrated,
            "cases_now_in_postgresql": len(postgres.list_cases()),
        }, indent=2))
        return 0
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"CASE MIGRATION FAILED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
