"""Synthetic demo records. No real customer or account information is used."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from .database import Database


def seed_demo_data(database: Database) -> int:
    if database.count_transactions() > 0:
        return 0
    now = datetime.now(timezone.utc).replace(microsecond=0)
    samples: list[tuple[str, str, float, int, str]] = [
        ("ACC-1042", "ACC-2081", 9_990, 110, "UPI"),
        ("ACC-1042", "ACC-3190", 9_980, 75, "IMPS"),
        ("ACC-1042", "ACC-2081", 8_990, 42, "UPI"),
        ("ACC-1042", "ACC-2081", 7_990, 20, "UPI"),
        ("ACC-2081", "ACC-1042", 7_950, 12, "NEFT"),
        ("ACC-7710", "ACC-8820", 48_500, 180, "RTGS"),
        ("ACC-7710", "ACC-8830", 1_25_000, 145, "RTGS"),
        ("ACC-5512", "ACC-8820", 2_500, 90, "UPI"),
        ("ACC-3301", "ACC-8820", 4_000, 70, "IMPS"),
        ("ACC-4420", "ACC-8820", 6_000, 55, "UPI"),
        ("ACC-9001", "ACC-9002", 2_400, 35, "CARD"),
        ("ACC-9002", "ACC-9003", 2_400, 30, "CARD"),
        ("ACC-9003", "ACC-9001", 2_400, 25, "CARD"),
        ("ACC-6140", "ACC-6141", 860, 15, "UPI"),
        ("ACC-6140", "ACC-6142", 1_250, 8, "UPI"),
        ("ACC-7250", "ACC-7260", 18_750, 5, "NEFT"),
    ]
    payloads: list[dict[str, Any]] = []
    for sender, receiver, amount, minutes_ago, channel in samples:
        payloads.append({
            "sender_account": sender,
            "receiver_account": receiver,
            "amount": amount,
            "currency": "INR",
            "occurred_at": (now - timedelta(minutes=minutes_ago)).isoformat(),
            "channel": channel,
            "counterparty": "Synthetic demo counterparty",
            "metadata": {"source": "synthetic_demo", "environment": "demo"},
        })
    database.insert_transactions(payloads, actor="demo-seed")
    return len(payloads)
