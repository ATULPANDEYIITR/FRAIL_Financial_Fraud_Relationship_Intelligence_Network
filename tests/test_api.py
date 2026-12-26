from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json

import pytest
from fastapi.testclient import TestClient

from src.frail.api import create_app
from src.frail.config import Settings
from src.frail.database import Database


@pytest.fixture()
def client(tmp_path):
    settings = Settings(
        app_env="test",
        database_path=str(tmp_path / "test.sqlite3"),
        demo_seed=False,
        api_key="test-secret",
        cors_origins=(),
    )
    app = create_app(settings, Database(settings.database_path))
    with TestClient(app) as test_client:
        yield test_client


def headers():
    return {"X-API-Key": "test-secret"}


def transaction(sender="ACC-A", receiver="ACC-B", amount=1500, minutes_ago=5):
    occurred_at = (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).isoformat()
    return {
        "sender_account": sender,
        "receiver_account": receiver,
        "amount": amount,
        "currency": "INR",
        "occurred_at": occurred_at,
        "channel": "UPI",
        "counterparty": "Test fixture",
    }


def test_api_rate_limit_returns_429_and_keeps_health_probe_available(tmp_path):
    settings = Settings(
        app_env="test",
        database_path=str(tmp_path / "rate-limit.sqlite3"),
        demo_seed=False,
        api_key="test-secret",
        cors_origins=("https://analyst.example",),
        rate_limit_requests=1,
        rate_limit_window_seconds=60,
    )
    with TestClient(create_app(settings, Database(settings.database_path))) as rate_client:
        assert rate_client.get("/api/health").status_code == 200
        request_headers = {**headers(), "Origin": "https://analyst.example"}
        first = rate_client.get("/api/summary", headers=request_headers)
        second = rate_client.get("/api/summary", headers=request_headers)
        assert first.status_code == 200
        assert second.status_code == 429
        assert second.headers["retry-after"].isdigit()
        assert second.headers["x-ratelimit-limit"] == "1"
        assert second.headers["x-content-type-options"] == "nosniff"
        assert second.headers["access-control-allow-origin"] == "https://analyst.example"
        assert "X-RateLimit-Remaining" in second.headers["access-control-expose-headers"]


def test_health_and_settings_do_not_expose_secret(client):
    health = client.get("/api/health")
    assert health.json()["status"] == "ok"
    ready = client.get("/api/ready")
    assert ready.status_code == 200
    assert ready.json()["ready"] is True
    assert health.json()["version"] == "1.6.0"
    assert health.headers["x-content-type-options"] == "nosniff"
    assert health.headers["x-frame-options"] == "DENY"
    assert "style-src 'self'" in health.headers["content-security-policy"]
    assert "unsafe-inline" not in health.headers["content-security-policy"]
    settings = client.get("/api/settings").json()
    assert settings["api_key_required"] is True
    assert settings["rate_limit"] == {
        "requests_per_window": 120,
        "window_seconds": 60,
        "scope": "per_client_address_per_process",
    }
    assert "api_key" not in settings
    assert "test-secret" not in str(settings)


def test_write_routes_require_api_key(client):
    response = client.post("/api/transactions", json=transaction())
    assert response.status_code == 401


def test_transaction_validation_and_risk_explanations(client):
    first = client.post("/api/transactions", headers=headers(), json=transaction("ACC-A", "ACC-B", 100_000, 3))
    second = client.post("/api/transactions", headers=headers(), json=transaction("ACC-B", "ACC-A", 100_000, 2))
    assert first.status_code == 201
    assert second.status_code == 201
    result = second.json()
    assert result["risk_score"] >= 70
    codes = {signal["code"] for signal in result["signals"]}
    assert {"high_value", "new_counterparty", "round_amount", "circular_flow"}.issubset(codes)
    invalid = client.post("/api/transactions", headers=headers(), json=transaction("ACC-X", "ACC-X", 10, 1))
    assert invalid.status_code == 422


def test_bulk_insert_network_summary_and_csv(client):
    payload = {"transactions": [transaction("ACC-1", "ACC-2", 900, 4), transaction("ACC-2", "ACC-3", 1200, 3)]}
    response = client.post("/api/transactions/bulk", headers=headers(), json=payload)
    assert response.status_code == 201
    assert response.json()["created_count"] == 2
    summary = client.get("/api/summary", headers=headers()).json()
    assert summary["total_transactions"] == 2
    assert summary["accounts_observed"] == 3
    network = client.get("/api/network", headers=headers()).json()
    assert len(network["nodes"]) == 3
    assert len(network["edges"]) == 2
    exported = client.get("/api/export.csv", headers=headers())
    assert exported.status_code == 200
    assert "transaction_id,sender_account,receiver_account" in exported.text


def test_case_lifecycle_and_audit(client):
    created = client.post("/api/transactions", headers=headers(), json=transaction())
    transaction_id = created.json()["id"]
    case = client.post("/api/cases", headers=headers(), json={
        "title": "Review linked transfer", "transaction_ids": [transaction_id],
        "risk_score": 55, "notes": "Initial review",
    })
    assert case.status_code == 201
    case_id = case.json()["id"]
    update = client.patch(f"/api/cases/{case_id}", headers=headers(), json={"status": "investigating"})
    assert update.status_code == 200
    assert update.json()["status"] == "investigating"
    note_update = client.patch(f"/api/cases/{case_id}", headers=headers(), json={"notes": "Second analyst review"})
    assert note_update.status_code == 200
    assert note_update.json()["notes"] == "Second analyst review"
    assert client.patch(f"/api/cases/{case_id}", headers=headers(), json={}).status_code == 422
    missing = client.post("/api/cases", headers=headers(), json={
        "title": "Unknown transfer", "transaction_ids": ["missing"], "risk_score": 50,
    })
    assert missing.status_code == 422
    assert len(client.get("/api/audit", headers=headers()).json()["items"]) >= 3



def test_csv_import_is_atomic_and_records_audit(client):
    csv_data = """sender_account,receiver_account,amount,currency,occurred_at,channel
ACC-CSV-A,ACC-CSV-B,1200,INR,2026-12-24T08:00:00+05:30,UPI
ACC-CSV-B,ACC-CSV-C,1500,INR,2026-12-24T08:01:00+05:30,IMPS
"""
    response = client.post("/api/transactions/import.csv", headers={**headers(), "Content-Type":"text/csv"}, content=csv_data)
    assert response.status_code == 201
    assert response.json()["created_count"] == 2
    assert client.get("/api/audit", headers=headers()).json()["items"][0]["actor"] == "csv-import"
    invalid = """sender_account,receiver_account,amount
ACC-CSV-X,ACC-CSV-Y,-10
"""
    rejected = client.post("/api/transactions/import.csv", headers={**headers(), "Content-Type":"text/csv"}, content=invalid)
    assert rejected.status_code == 422
    assert rejected.json()["detail"]["message"].startswith("CSV import is atomic")
    assert client.get("/api/summary", headers=headers()).json()["total_transactions"] == 2


def test_csv_export_escapes_spreadsheet_formulas(client):
    created = client.post("/api/transactions", headers=headers(), json={
        **transaction("ACC-SAFE", "ACC-DEST", 1200, 2), "channel": "=SUM(1,1)"
    })
    assert created.status_code == 201
    exported = client.get("/api/export.csv", headers=headers())
    assert "'=SUM(1,1)" in exported.text


def test_search_and_risk_filters(client):
    client.post("/api/transactions", headers=headers(), json=transaction("ACC-SEARCH", "ACC-OTHER", 1000, 3))
    response = client.get("/api/transactions", headers=headers(), params={"q": "acc-search", "risk": "all"})
    assert response.status_code == 200
    assert response.json()["count"] == 1
    assert client.get("/api/transactions", headers=headers(), params={"risk": "unknown"}).status_code == 422


def test_production_requires_api_key():
    settings = Settings(app_env="production", database_path=":memory:", demo_seed=False, api_key="")
    with pytest.raises(RuntimeError, match="API_KEY"):
        create_app(settings)
    weak_key = Settings(app_env="production", database_path=":memory:", demo_seed=False, api_key="short")
    with pytest.raises(RuntimeError, match="32 characters"):
        create_app(weak_key)
    seeded_production = Settings(
        app_env="production", database_path=":memory:", demo_seed=True, api_key="x" * 32
    )
    with pytest.raises(RuntimeError, match="DEMO_SEED must be false"):
        create_app(seeded_production)


def test_mixed_currency_totals_are_not_added_together(client):
    payload = {"transactions": [
        transaction("ACC-INR", "ACC-USD", 1200, 4),
        {**transaction("ACC-USD", "ACC-EUR", 50, 3), "currency": "USD"},
    ]}
    inserted = client.post("/api/transactions/bulk", headers=headers(), json=payload)
    assert inserted.status_code == 201
    summary = client.get("/api/summary", headers=headers()).json()
    assert summary["total_volume"] is None
    assert summary["total_volume_by_currency"] == {"INR": 1200.0, "USD": 50.0}
    network = client.get("/api/network", headers=headers()).json()
    mixed_node = next(node for node in network["nodes"] if node["id"] == "ACC-USD")
    assert mixed_node["total_volume"] is None
    assert set(mixed_node["volume_by_currency"]) == {"INR", "USD"}


def test_read_routes_are_protected_when_api_key_is_configured(client):
    assert client.get("/api/summary").status_code == 401
    assert client.get("/api/transactions").status_code == 401
    assert client.get("/api/audit").status_code == 401


def test_sender_velocity_and_shared_recipient_signals(client):
    for index in range(4):
        response = client.post("/api/transactions", headers=headers(), json=transaction(
            "ACC-FAST", f"ACC-DEST-{index}", 500, 8 - index,
        ))
        assert response.status_code == 201
    velocity_rows = client.get("/api/transactions", headers=headers(), params={"q": "ACC-FAST"}).json()["items"]
    assert any("velocity" in {signal["code"] for signal in item["signals"]} for item in velocity_rows)

    for index in range(4):
        response = client.post("/api/transactions", headers=headers(), json=transaction(
            f"ACC-SOURCE-{index}", "ACC-HUB", 550, 30 - index,
        ))
        assert response.status_code == 201
    hub_rows = client.get("/api/transactions", headers=headers(), params={"q": "ACC-HUB"}).json()["items"]
    assert any("shared_counterparty" in {signal["code"] for signal in item["signals"]} for item in hub_rows)


def test_dashboard_and_synthetic_seed_are_available(tmp_path):
    settings = Settings(
        app_env="test", database_path=str(tmp_path / "seed.sqlite3"),
        demo_seed=True, api_key="", cors_origins=(),
    )
    with TestClient(create_app(settings)) as seeded_client:
        assert seeded_client.get("/").status_code == 200
        script = seeded_client.get("/static/app.js")
        assert script.status_code == 200
        assert "showTransactionDetails" in script.text
        assert "saveCaseNotes" in script.text
        page = seeded_client.get("/")
        assert "transaction-detail-dialog" in page.text
        assert "if(!dialog.open)dialog.showModal()" in script.text
        assert seeded_client.get("/api/summary").json()["total_transactions"] == 16



def test_advanced_analytics_endpoint_exposes_explainable_metrics(client):
    rows = [
        transaction("ACC-A", "ACC-B", 1000, 25),
        transaction("ACC-A", "ACC-C", 1100, 20),
        transaction("ACC-A", "ACC-D", 900, 15),
        transaction("ACC-A", "ACC-E", 1200, 10),
        transaction("ACC-F", "ACC-HUB", 700, 8),
        transaction("ACC-G", "ACC-HUB", 800, 7),
        transaction("ACC-I", "ACC-HUB", 900, 6),
        transaction("ACC-J", "ACC-HUB", 1000, 5),
    ]
    response = client.post("/api/transactions/bulk", headers=headers(), json={"transactions": rows})
    assert response.status_code == 201
    analytics = client.get("/api/analytics", headers=headers())
    assert analytics.status_code == 200
    body = analytics.json()
    assert body["risk_drivers"]
    assert body["network_intelligence"]["centrality"]
    assert body["concentration"]["sender_count_hhi"] > 0
    assert body["flow_patterns"]["fan_in_burst_count"] >= 1
    assert body["flow_patterns"]["fan_out_burst_count"] >= 1


def test_account_profile_returns_counterparties_and_activity(client):
    client.post("/api/transactions/bulk", headers=headers(), json={"transactions": [
        transaction("ACC-PROFILE", "ACC-LEFT", 900, 4),
        transaction("ACC-RIGHT", "ACC-PROFILE", 1200, 3),
        transaction("ACC-PROFILE", "ACC-LEFT", 1100, 2),
    ]})
    response = client.get("/api/accounts/ACC-PROFILE", headers=headers())
    assert response.status_code == 200
    body = response.json()
    assert body["account"]["id"] == "ACC-PROFILE"
    assert body["account"]["inbound_transactions"] == 1
    assert body["account"]["outbound_transactions"] == 2
    assert {item["account_id"] for item in body["counterparties"]} == {"ACC-LEFT", "ACC-RIGHT"}
    assert len(body["recent_transactions"]) == 3


def test_account_profile_is_protected_and_unknown_accounts_return_404(client):
    assert client.get("/api/accounts/ACC-X").status_code == 401
    assert client.get("/api/accounts/ACC-X", headers=headers()).status_code == 404


def test_rapid_pass_through_signal_links_related_transaction(client):
    first = client.post("/api/transactions", headers=headers(), json=transaction("ACC-SOURCE", "ACC-MIDDLE", 5000, 12))
    second = client.post("/api/transactions", headers=headers(), json=transaction("ACC-MIDDLE", "ACC-TARGET", 4500, 5))
    assert first.status_code == 201
    assert second.status_code == 201
    signals = second.json()["signals"]
    pass_through = next(item for item in signals if item["code"] == "rapid_pass_through")
    assert first.json()["id"] in pass_through["related_transaction_ids"]


def test_advanced_analytics_page_rank_is_normalised_and_repeatable(client):
    payload = {"transactions": [
        transaction("ACC-CENTRAL", "ACC-LEAF-1", 900, 10),
        transaction("ACC-CENTRAL", "ACC-LEAF-2", 950, 9),
        transaction("ACC-LEAF-1", "ACC-HUB", 800, 8),
        transaction("ACC-LEAF-2", "ACC-HUB", 850, 7),
        transaction("ACC-HUB", "ACC-DEST", 700, 6),
    ]}
    assert client.post("/api/transactions/bulk", headers=headers(), json=payload).status_code == 201
    first = client.get("/api/analytics", headers=headers()).json()
    second = client.get("/api/analytics", headers=headers()).json()
    ranks = [row["pagerank"] for row in first["network_intelligence"]["centrality"]]
    assert abs(sum(ranks) - 1.0) < 0.0001
    assert first["network_intelligence"]["centrality"] == second["network_intelligence"]["centrality"]


def test_analytics_rejects_invalid_lookback(client):
    assert client.get("/api/analytics?days=0", headers=headers()).status_code == 422
    assert client.get("/api/analytics?days=366", headers=headers()).status_code == 422


def test_audit_chain_detects_modified_events(tmp_path):
    database = Database(str(tmp_path / "audit-chain.sqlite3"))
    database.initialize()
    database.insert_transaction({
        "sender_account": "ACC-CHAIN-A", "receiver_account": "ACC-CHAIN-B",
        "amount": 500.0, "currency": "INR",
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "channel": "UPI", "counterparty": "", "metadata": {},
    })
    database.insert_transaction({
        "sender_account": "ACC-CHAIN-B", "receiver_account": "ACC-CHAIN-C",
        "amount": 750.0, "currency": "INR",
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "channel": "IMPS", "counterparty": "", "metadata": {},
    })
    valid = database.verify_audit_chain()
    assert valid["valid"] is True
    assert valid["events_checked"] == 2
    retained = database.list_audit(limit=10)
    assert retained[0]["previous_hash"] == retained[1]["event_hash"]
    oldest_id = retained[-1]["id"]
    with database.connect() as connection:
        connection.execute(
            "UPDATE audit_log SET detail_json = ? WHERE id = ?",
            ('{"amount":9999,"currency":"INR"}', oldest_id),
        )
    invalid = database.verify_audit_chain()
    assert invalid["valid"] is False
    assert invalid["first_invalid_event_id"] == oldest_id
    assert invalid["externally_anchored"] is False


def test_legacy_audit_rows_are_backfilled_on_database_initialization(tmp_path):
    import sqlite3

    path = tmp_path / "legacy.sqlite3"
    connection = sqlite3.connect(path)
    connection.execute("""CREATE TABLE audit_log (
        id TEXT PRIMARY KEY, actor TEXT NOT NULL, action TEXT NOT NULL,
        entity_type TEXT NOT NULL, entity_id TEXT NOT NULL,
        detail_json TEXT NOT NULL, created_at TEXT NOT NULL
    )""")
    connection.execute("""INSERT INTO audit_log VALUES
        ('legacy-1','analyst','case.created','case','case-1','{}','2026-12-24T08:00:00+00:00')""")
    connection.commit()
    connection.close()
    database = Database(str(path))
    database.initialize()
    verified = database.verify_audit_chain()
    assert verified["valid"] is True
    assert verified["events_checked"] == 1
    assert database.list_audit()[0]["event_hash"]


def test_audit_chain_verification_endpoint_requires_key_and_reports_integrity(client):
    assert client.get("/api/audit/verify").status_code == 401
    result = client.get("/api/audit/verify", headers=headers())
    assert result.status_code == 200
    assert result.json()["valid"] is True
    assert result.json()["algorithm"] == "SHA-256"


def test_case_evidence_pack_has_a_digest_and_related_records(client):
    first = client.post("/api/transactions", headers=headers(), json=transaction("ACC-EVID-A", "ACC-EVID-B", 5000, 12))
    second = client.post("/api/transactions", headers=headers(), json=transaction("ACC-EVID-B", "ACC-EVID-C", 4500, 5))
    assert first.status_code == 201 and second.status_code == 201
    case_response = client.post("/api/cases", headers=headers(), json={
        "title": "Linked pass-through review",
        "transaction_ids": [second.json()["id"]],
        "risk_score": second.json()["risk_score"],
        "notes": "Synthetic test case",
    })
    case_id = case_response.json()["id"]
    response = client.get(f"/api/cases/{case_id}/evidence.json", headers=headers())
    assert response.status_code == 200
    pack = response.json()
    assert pack["manifest"]["digest_algorithm"] == "SHA-256"
    assert pack["manifest"]["linked_evidence_count"] >= 1
    assert first.json()["id"] in pack["evidence"]["linked_transaction_ids"]
    assert len(pack["manifest"]["digest"]) == 64
    canonical = json.dumps(
        pack["evidence"], sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, default=str,
    )
    recalculated = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    assert recalculated == pack["manifest"]["digest"]
    assert pack["manifest"]["externally_signed"] is False


def test_case_evidence_pack_is_protected_and_missing_cases_return_404(client):
    assert client.get("/api/cases/missing/evidence.json").status_code == 401
    assert client.get("/api/cases/missing/evidence.json", headers=headers()).status_code == 404


def test_network_path_finds_the_shortest_observed_directed_route(client):
    first = client.post("/api/transactions", headers=headers(), json=transaction("ACC-PATH-A", "ACC-PATH-B", 700, 12))
    second = client.post("/api/transactions", headers=headers(), json=transaction("ACC-PATH-B", "ACC-PATH-C", 650, 11))
    client.post("/api/transactions", headers=headers(), json=transaction("ACC-PATH-A", "ACC-PATH-X", 600, 10))
    client.post("/api/transactions", headers=headers(), json=transaction("ACC-PATH-X", "ACC-PATH-Y", 550, 9))
    client.post("/api/transactions", headers=headers(), json=transaction("ACC-PATH-Y", "ACC-PATH-C", 500, 8))

    response = client.get(
        "/api/network/path",
        headers=headers(),
        params={"source": "acc-path-a", "target": "ACC-PATH-C", "max_depth": 3},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["found"] is True
    assert result["path"] == ["ACC-PATH-A", "ACC-PATH-B", "ACC-PATH-C"]
    assert result["hop_count"] == 2
    assert result["edges"][0]["transaction_ids"] == [first.json()["id"]]
    assert result["edges"][1]["transaction_ids"] == [second.json()["id"]]
    assert "not proof" in result["interpretation"]


def test_network_path_respects_depth_direction_and_input_validation(client):
    client.post("/api/transactions", headers=headers(), json=transaction("ACC-DIR-A", "ACC-DIR-B", 700, 12))
    client.post("/api/transactions", headers=headers(), json=transaction("ACC-DIR-B", "ACC-DIR-C", 650, 11))

    shallow = client.get(
        "/api/network/path",
        headers=headers(),
        params={"source": "ACC-DIR-A", "target": "ACC-DIR-C", "max_depth": 1},
    )
    assert shallow.status_code == 200
    assert shallow.json()["found"] is False

    reverse = client.get(
        "/api/network/path",
        headers=headers(),
        params={"source": "ACC-DIR-C", "target": "ACC-DIR-A", "max_depth": 3},
    )
    assert reverse.status_code == 200
    assert reverse.json()["found"] is False

    assert client.get(
        "/api/network/path",
        headers=headers(),
        params={"source": "ACC-DIR-A", "target": "ACC-DIR-A", "max_depth": 3},
    ).status_code == 422
    assert client.get(
        "/api/network/path",
        headers=headers(),
        params={"source": "ACC-DIR-A", "target": "ACC-DIR-C", "max_depth": 7},
    ).status_code == 422


def test_network_path_requires_api_key_when_configured(client):
    assert client.get("/api/network/path", params={"source": "ACC-A", "target": "ACC-B"}).status_code == 401


def test_network_path_keeps_edge_volumes_separate_by_currency(client):
    first = transaction("ACC-MULTI-A", "ACC-MULTI-B", 1000, 12)
    second = {**transaction("ACC-MULTI-A", "ACC-MULTI-B", 50, 11), "currency": "USD"}
    inserted = client.post(
        "/api/transactions/bulk",
        headers=headers(),
        json={"transactions": [first, second]},
    )
    assert inserted.status_code == 201

    response = client.get(
        "/api/network/path",
        headers=headers(),
        params={"source": "ACC-MULTI-A", "target": "ACC-MULTI-B", "max_depth": 1},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["found"] is True
    assert result["hop_count"] == 1
    edge = result["edges"][0]
    assert edge["transaction_count"] == 2
    assert edge["volume_by_currency"] == {"INR": 1000.0, "USD": 50.0}
    assert edge["total_volume"] is None


def test_network_path_reports_unobserved_accounts_without_inventing_edges(client):
    response = client.get(
        "/api/network/path",
        headers=headers(),
        params={"source": "ACC-NOT-OBSERVED", "target": "ACC-ALSO-MISSING", "max_depth": 4},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["found"] is False
    assert "Source account was not observed" in result["reason"]
    assert result["path"] == []
    assert result["edges"] == []

