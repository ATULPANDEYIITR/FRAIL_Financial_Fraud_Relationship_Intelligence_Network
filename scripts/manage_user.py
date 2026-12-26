"""Bootstrap and administer FRAIL named users without public self-registration."""
from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.frail.postgres import PostgresStore  # noqa: E402
from src.frail.security import hash_password  # noqa: E402


def read_password(password_stdin: bool) -> str:
    if password_stdin:
        value = sys.stdin.readline().rstrip("\r\n")
    else:
        value = getpass.getpass("Password (minimum 12 characters): ")
        confirmation = getpass.getpass("Confirm password: ")
        if value != confirmation:
            raise ValueError("Passwords do not match.")
    if len(value) < 12 or len(value) > 128:
        raise ValueError("Password must contain between 12 and 128 characters.")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database-url",
        default=os.getenv("DATABASE_URL", ""),
        help="PostgreSQL connection URL (defaults to DATABASE_URL)",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    for command in ("create-admin", "create-user"):
        child = subparsers.add_parser(command)
        child.add_argument("--username", required=True)
        child.add_argument("--display-name", required=True)
        child.add_argument("--password-stdin", action="store_true")
        if command == "create-user":
            child.add_argument(
                "--role",
                required=True,
                choices=("admin", "investigator", "analyst", "viewer"),
            )

    subparsers.add_parser("list-users")
    args = parser.parse_args()

    if not args.database_url:
        parser.error("DATABASE_URL or --database-url is required.")

    try:
        store = PostgresStore(args.database_url)
        store.initialize()

        if args.command == "list-users":
            print(json.dumps(store.list_users(), indent=2))
            return 0

        if args.command == "create-admin":
            if any(user["role"] == "admin" and user["is_active"] for user in store.list_users()):
                raise ValueError("An active administrator already exists. Use create-user --role admin.")
            role = "admin"
        else:
            if not any(user["role"] == "admin" and user["is_active"] for user in store.list_users()):
                raise ValueError("Bootstrap an administrator first with create-admin.")
            role = args.role

        password = read_password(args.password_stdin)
        user = store.create_user(
            username=args.username.strip().lower(),
            display_name=args.display_name.strip(),
            password_hash=hash_password(password),
            role=role,
            actor_username="bootstrap-cli",
        )
        print(json.dumps(user, indent=2))
        return 0
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"USER ADMINISTRATION FAILED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
