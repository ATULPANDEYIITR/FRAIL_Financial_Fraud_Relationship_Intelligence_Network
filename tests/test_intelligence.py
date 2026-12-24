from __future__ import annotations

from datetime import datetime, timedelta, timezone

from src.frail.engine import analyse_transactions
from src.frail.intelligence import build_account_profile, build_advanced_analytics


def make_transaction(index: int, sender: str, receiver: str, amount: float, occurred_at: datetime) -> dict:
    return {
        "id": f"tx-{index:03d}",
        "sender_account": sender,
        "receiver_account": receiver,
        "amount": amount,
        "currency": "INR",
        "occurred_at": occurred_at.isoformat(),
        "channel": "UPI",
        "counterparty": "synthetic",
        "metadata": {},
        "created_at": occurred_at.isoformat(),
    }


def test_sender_baseline_detects_robust_amount_outlier_only_after_five_observations():
    start = datetime(2026, 12, 24, 7, 0, tzinfo=timezone.utc)
    amounts = [100.0, 102.0, 98.0, 101.0, 99.0, 10_000.0]
    records = [
        make_transaction(i, "ACC-BASELINE", f"ACC-DEST-{i}", value, start + timedelta(minutes=i))
        for i, value in enumerate(amounts)
    ]
    result = analyse_transactions(records)
    last = next(item for item in result if item["id"] == "tx-005")
    earlier = next(item for item in result if item["id"] == "tx-004")
    assert "amount_outlier" in {signal["code"] for signal in last["signals"]}
    assert "amount_outlier" not in {signal["code"] for signal in earlier["signals"]}


def test_fan_in_and_fan_out_are_temporal_and_currency_aware():
    start = datetime(2026, 12, 24, 7, 0, tzinfo=timezone.utc)
    records = [
        make_transaction(i, "ACC-SENDER", f"ACC-R-{i}", 500.0, start + timedelta(minutes=i))
        for i in range(4)
    ]
    records.extend(
        make_transaction(i + 10, f"ACC-S-{i}", "ACC-HUB", 500.0, start + timedelta(minutes=i + 5))
        for i in range(4)
    )
    result = analyse_transactions(records)
    codes = {signal["code"] for item in result for signal in item["signals"]}
    assert "fan_out_burst" in codes
    assert "fan_in_burst" in codes


def test_advanced_analytics_separates_currency_concentration():
    start = datetime(2026, 12, 24, 7, 0, tzinfo=timezone.utc)
    records = [
        make_transaction(1, "ACC-A", "ACC-B", 100.0, start),
        {**make_transaction(2, "ACC-A", "ACC-C", 200.0, start + timedelta(minutes=1)), "currency": "USD"},
        make_transaction(3, "ACC-D", "ACC-C", 100.0, start + timedelta(minutes=2)),
    ]
    analysed = analyse_transactions(records)
    analytics = build_advanced_analytics(analysed)
    assert set(analytics["dataset"]["volume_by_currency"]) == {"INR", "USD"}
    assert set(analytics["concentration"]["sender_volume_hhi_by_currency"]) == {"INR", "USD"}
    assert analytics["concentration"]["sender_count_hhi"] > 0


def test_account_dossier_exposes_risk_and_counterparty_context():
    start = datetime(2026, 12, 24, 7, 0, tzinfo=timezone.utc)
    analysed = analyse_transactions([
        make_transaction(1, "ACC-FOCAL", "ACC-ONE", 100.0, start),
        make_transaction(2, "ACC-TWO", "ACC-FOCAL", 200.0, start + timedelta(minutes=1)),
    ])
    profile = build_account_profile(analysed, "acc-focal")
    assert profile is not None
    assert profile["account"]["inbound_transactions"] == 1
    assert profile["account"]["outbound_transactions"] == 1
    assert profile["account"]["unique_counterparties"] == 2
    assert build_account_profile(analysed, "ACC-MISSING") is None
