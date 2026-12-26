from __future__ import annotations

from datetime import datetime, timezone
import os

import pytest
from fastapi.testclient import TestClient

from src.frail.api import create_app
from src.frail.config import Settings
from src.frail.database import Database
from src.frail.postgres import PostgresStore
from src.frail.security import hash_password


DATABASE_URL = os.getenv("TEST_DATABASE_URL", "")


@pytest.fixture()
def postgres_store():
    if not DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL is not configured; PostgreSQL integration tests are skipped.")
    store = PostgresStore(DATABASE_URL)
    store.initialize()
    with store.connect() as connection:
        connection.execute(
            "TRUNCATE frail_sessions, frail_cases, frail_audit_events, frail_users RESTART IDENTITY CASCADE"
        )
        connection.execute(
            "UPDATE frail_audit_head SET terminal_hash = repeat('0', 64) WHERE singleton = TRUE"
        )
    return store


def create_named_user(store, username, role):
    return store.create_user(
        username=username,
        display_name=username.title(),
        password_hash=hash_password("A-Strong-Password-123!"),
        role=role,
    )


def auth_settings(tmp_path):
    return Settings(
        app_env="test",
        database_path=str(tmp_path / "transactions.sqlite3"),
        demo_seed=False,
        api_key="",
        cors_origins=(),
        auth_enabled=True,
        database_url=DATABASE_URL,
    )


def login(client, username="admin"):
    response = client.post(
        "/api/auth/login",
        json={"username": username, "password": "A-Strong-Password-123!"},
    )
    assert response.status_code == 200, response.text
    csrf = client.cookies.get("frail_csrf")
    assert csrf
    return {"X-CSRF-Token": csrf}


def transaction_payload(sender="ACC-START", receiver="ACC-END"):
    return {
        "sender_account": sender,
        "receiver_account": receiver,
        "amount": 1250.0,
        "currency": "INR",
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "channel": "UPI",
        "counterparty": "PostgreSQL test fixture",
    }


def test_named_login_csrf_and_role_based_investigation_lifecycle(tmp_path, postgres_store):
    create_named_user(postgres_store, "admin", "admin")
    create_named_user(postgres_store, "case-analyst", "analyst")
    create_named_user(postgres_store, "read-only", "viewer")
    settings = auth_settings(tmp_path)
    database = Database(settings.database_path)

    with TestClient(create_app(settings, database, postgres_store)) as admin:
        assert admin.get("/api/summary").status_code == 401
        admin_headers = login(admin)

        profile = admin.get("/api/auth/me")
        assert profile.status_code == 200
        assert profile.json()["user"]["username"] == "admin"
        assert "user.manage" in profile.json()["user"]["permissions"]

        blocked_without_csrf = admin.post(
            "/api/transactions", json=transaction_payload()
        )
        assert blocked_without_csrf.status_code == 403
        created_transaction = admin.post(
            "/api/transactions",
            headers=admin_headers,
            json=transaction_payload(),
        )
        assert created_transaction.status_code == 201
        transaction_id = created_transaction.json()["id"]

        created_user = admin.post(
            "/api/admin/users",
            headers=admin_headers,
            json={
                "username": "new-investigator",
                "display_name": "New Investigator",
                "password": "A-Strong-Password-123!",
                "role": "investigator",
            },
        )
        assert created_user.status_code == 201
        assert created_user.json()["user"]["role"] == "investigator"
        assert admin.get("/api/admin/users").status_code == 200

        with TestClient(create_app(settings, database, postgres_store)) as analyst:
            analyst_headers = login(analyst, "case-analyst")
            created_case = analyst.post(
                "/api/cases",
                headers=analyst_headers,
                json={
                    "title": "Analyst-owned investigation",
                    "transaction_ids": [transaction_id],
                    "risk_score": 62,
                    "notes": "Initial triage",
                },
            )
            assert created_case.status_code == 201, created_case.text
            case_id = created_case.json()["id"]
            assert created_case.json()["created_by_username"] == "case-analyst"

            notes = analyst.patch(
                f"/api/cases/{case_id}",
                headers=analyst_headers,
                json={"notes": "Additional evidence reviewed"},
            )
            assert notes.status_code == 200
            assert notes.json()["revision"] == 2

            forbidden_status = analyst.patch(
                f"/api/cases/{case_id}",
                headers=analyst_headers,
                json={"status": "investigating"},
            )
            assert forbidden_status.status_code == 403
            assert analyst.get("/api/audit").status_code == 403
            assert analyst.get("/api/cases").status_code == 200

        with TestClient(create_app(settings, database, postgres_store)) as viewer:
            viewer_headers = login(viewer, "read-only")
            assert viewer.get("/api/cases").status_code == 200
            assert viewer.get("/api/transactions").status_code == 200
            assert viewer.get("/api/audit").status_code == 403
            denied_write = viewer.post(
                "/api/transactions",
                headers=viewer_headers,
                json=transaction_payload("ACC-VIEW", "ACC-NO-WRITE"),
            )
            assert denied_write.status_code == 403
            assert viewer.patch(
                f"/api/cases/{case_id}",
                headers=viewer_headers,
                json={"notes": "must not be written"},
            ).status_code == 403

        investigator = postgres_store.create_user(
            username="status-investigator",
            display_name="Status Investigator",
            password_hash=hash_password("A-Strong-Password-123!"),
            role="investigator",
        )
        assert investigator["role"] == "investigator"
        with TestClient(create_app(settings, database, postgres_store)) as reviewer:
            reviewer_headers = login(reviewer, "status-investigator")
            update = reviewer.patch(
                f"/api/cases/{case_id}",
                headers=reviewer_headers,
                json={"status": "investigating"},
            )
            assert update.status_code == 200
            assert update.json()["status"] == "investigating"
            assert update.json()["revision"] == 3
            evidence = reviewer.get(f"/api/cases/{case_id}/evidence.json")
            assert evidence.status_code == 200
            assert evidence.json()["evidence"]["case"]["id"] == case_id
            assert any(event["entity_id"] == transaction_id for event in evidence.json()["evidence"]["audit_events"])

        combined_audit = admin.get("/api/audit")
        assert combined_audit.status_code == 200
        assert any(event["entity_id"] == transaction_id for event in combined_audit.json()["items"])
        combined_integrity = admin.get("/api/audit/verify").json()
        assert combined_integrity["valid"] is True
        assert combined_integrity["storage"] == "sqlite+postgresql"

    stored = postgres_store.get_case(case_id)
    assert stored is not None
    assert stored["status"] == "investigating"
    assert stored["transaction_ids"] == [transaction_id]
    audit = postgres_store.verify_audit_chain()
    assert audit["valid"] is True
    assert audit["events_checked"] >= 7


def test_authentication_locks_account_after_five_bad_passwords(tmp_path, postgres_store):
    create_named_user(postgres_store, "locked-user", "viewer")
    settings = auth_settings(tmp_path)
    with TestClient(create_app(settings, Database(settings.database_path), postgres_store)) as client:
        for _ in range(5):
            response = client.post(
                "/api/auth/login",
                json={"username": "locked-user", "password": "incorrect"},
            )
            assert response.status_code == 401
        correct_password_while_locked = client.post(
            "/api/auth/login",
            json={"username": "locked-user", "password": "A-Strong-Password-123!"},
        )
        assert correct_password_while_locked.status_code == 401
    account = postgres_store.get_user_by_username("locked-user")
    assert account is not None
    assert account["locked_until"] is not None


def test_last_active_administrator_cannot_be_demoted(tmp_path, postgres_store):
    admin = create_named_user(postgres_store, "only-admin", "admin")

    with pytest.raises(ValueError, match="last active administrator"):
        postgres_store.update_user(
            user_id=admin["id"],
            role="analyst",
            is_active=None,
            actor_id=admin["id"],
            actor_username=admin["username"],
        )

    assert postgres_store.get_user_by_username("only-admin")["role"] == "admin"


def test_legacy_sqlite_cases_migrate_once_and_preserve_ids_and_links(tmp_path, postgres_store):
    database = Database(str(tmp_path / "legacy.sqlite3"))
    database.initialize()
    transaction_id = "legacy-transaction-001"
    legacy_case = database.create_case(
        "Legacy investigation",
        [transaction_id],
        48,
        "Preserve this historical note",
        actor="legacy-analyst",
    )
    create_named_user(postgres_store, "migration-admin", "admin")

    migrated = postgres_store.migrate_legacy_cases(database.list_cases())
    repeated = postgres_store.migrate_legacy_cases(database.list_cases())

    assert migrated == 1
    assert repeated == 0
    restored = postgres_store.get_case(legacy_case["id"])
    assert restored is not None
    assert restored["transaction_ids"] == [transaction_id]
    assert restored["notes"] == "Preserve this historical note"
    assert restored["created_by_username"] == "migration-admin"
    assert postgres_store.verify_audit_chain()["valid"] is True



def test_disabling_user_revokes_existing_browser_session(tmp_path, postgres_store):
    create_named_user(postgres_store, "session-admin", "admin")
    user = create_named_user(postgres_store, "session-target", "viewer")
    settings = auth_settings(tmp_path)
    database = Database(settings.database_path)

    with TestClient(create_app(settings, database, postgres_store)) as admin_client:
        admin_headers = login(admin_client, "session-admin")
        with TestClient(create_app(settings, database, postgres_store)) as user_client:
            login(user_client, "session-target")
            assert user_client.get("/api/summary").status_code == 200

            disabled = admin_client.patch(
                f"/api/admin/users/{user['id']}",
                headers=admin_headers,
                json={"is_active": False},
            )
            assert disabled.status_code == 200
            assert disabled.json()["user"]["is_active"] is False
            assert user_client.get("/api/summary").status_code == 401

            refreshed = postgres_store.get_session_user(
                user_client.cookies.get("frail_session")
            )
            assert refreshed is None
