"""Advanced transaction, network, temporal, and account intelligence."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import hashlib
import json
from typing import Any


def _time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)


def _hhi(values: list[float]) -> float:
    total = sum(values)
    if total <= 0:
        return 0.0
    return round(sum((value / total * 100) ** 2 for value in values), 2)


def _pagerank(nodes: set[str], edges: dict[str, dict[str, int]], iterations: int = 35) -> dict[str, float]:
    if not nodes:
        return {}
    count = len(nodes)
    damping = 0.85
    ordered_nodes = sorted(nodes)
    ranks = {node: 1.0 / count for node in ordered_nodes}
    outgoing = {node: sum(edges.get(node, {}).values()) for node in ordered_nodes}
    ordered_edges = {node: edges.get(node, {}) for node in ordered_nodes}
    for _ in range(iterations):
        dangling = sum(ranks[node] for node in ordered_nodes if outgoing[node] == 0)
        next_ranks = {node: (1.0 - damping) / count + damping * dangling / count for node in ordered_nodes}
        for source, targets in ordered_edges.items():
            total = outgoing.get(source, 0)
            if total <= 0:
                continue
            for target, weight in targets.items():
                next_ranks[target] += damping * ranks[source] * weight / total
        ranks = next_ranks
    total_rank = sum(ranks.values()) or 1.0
    return {node: value / total_rank for node, value in ranks.items()}


def _network_centrality(analysed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    nodes: set[str] = set()
    outgoing: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    inbound: Counter[str] = Counter()
    outbound: Counter[str] = Counter()
    for item in analysed:
        source, target = item["sender_account"], item["receiver_account"]
        nodes.update((source, target))
        outgoing[source][target] += 1
        outbound[source] += 1
        inbound[target] += 1
    ranks = _pagerank(nodes, outgoing)
    rows = []
    for account in sorted(nodes):
        rows.append({
            "account_id": account,
            "inbound_transactions": inbound[account],
            "outbound_transactions": outbound[account],
            "unique_outbound_counterparties": len(outgoing.get(account, {})),
            "pagerank": round(ranks.get(account, 0.0), 6),
        })
    return sorted(rows, key=lambda item: (-item["pagerank"], -(item["inbound_transactions"] + item["outbound_transactions"]), item["account_id"]))


def build_advanced_analytics(
    analysed: list[dict[str, Any]], lookback_days: int = 30
) -> dict[str, Any]:
    """Return bounded, explainable descriptive analytics for the current dataset."""
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=lookback_days)
    daily: dict[str, dict[str, Any]] = {}
    driver_counts: Counter[str] = Counter()
    driver_points: Counter[str] = Counter()
    driver_labels: dict[str, str] = {}
    sender_counts: Counter[str] = Counter()
    sender_volume_by_currency: dict[str, Counter[str]] = defaultdict(Counter)
    volume_by_currency: Counter[str] = Counter()
    flagged_by_day: Counter[str] = Counter()
    pass_through = fan_in = fan_out = circular = 0

    for item in analysed:
        timestamp = _time(item["occurred_at"])
        sender = item["sender_account"]
        day = timestamp.date().isoformat()
        amount = float(item["amount"])
        currency = item["currency"]
        sender_counts[sender] += 1
        sender_volume_by_currency[currency][sender] += amount
        volume_by_currency[currency] += amount
        if timestamp >= start:
            bucket = daily.setdefault(day, {
                "date": day, "transaction_count": 0, "flagged_count": 0,
                "high_risk_count": 0, "volume_by_currency": {},
            })
            bucket["transaction_count"] += 1
            bucket["volume_by_currency"][currency] = bucket["volume_by_currency"].get(currency, 0.0) + amount
            if item["risk_score"] >= 40:
                bucket["flagged_count"] += 1
                flagged_by_day[day] += 1
            if item["risk_level"] == "high":
                bucket["high_risk_count"] += 1
        for signal in item.get("signals", []):
            code = signal["code"]
            driver_counts[code] += 1
            driver_points[code] += int(signal.get("points", 0))
            driver_labels[code] = signal.get("label", code)
            if code == "rapid_pass_through":
                pass_through += 1
            elif code == "fan_in_burst":
                fan_in += 1
            elif code == "fan_out_burst":
                fan_out += 1
            elif code == "circular_flow":
                circular += 1

    trends = []
    for key in sorted(daily):
        row = daily[key]
        row["volume_by_currency"] = {currency: round(value, 2) for currency, value in row["volume_by_currency"].items()}
        trends.append(row)

    total_signals = sum(driver_counts.values()) or 1
    drivers = [
        {
            "code": code, "label": driver_labels[code], "occurrences": count,
            "point_contribution": driver_points[code],
            "share_percent": round(count / total_signals * 100, 2),
        }
        for code, count in driver_counts.most_common()
    ]
    sender_count_hhi = _hhi([float(value) for value in sender_counts.values()])
    volume_hhi = {currency: _hhi(list(accounts.values())) for currency, accounts in sender_volume_by_currency.items()}
    top_senders = [
        {"account_id": account, "transaction_count": count,
         "share_percent": round(count / max(len(analysed), 1) * 100, 2)}
        for account, count in sender_counts.most_common(10)
    ]
    return {
        "lookback_days": lookback_days,
        "dataset": {
            "transaction_count": len(analysed),
            "earliest_transaction": min(analysed, key=lambda item: _time(item["occurred_at"]))["occurred_at"] if analysed else None,
            "latest_transaction": max(analysed, key=lambda item: _time(item["occurred_at"]))["occurred_at"] if analysed else None,
            "currency_count": len(volume_by_currency),
            "volume_by_currency": {key: round(value, 2) for key, value in volume_by_currency.items()},
        },
        "trends": trends,
        "risk_drivers": drivers,
        "flow_patterns": {
            "rapid_pass_through_count": pass_through,
            "fan_in_burst_count": fan_in,
            "fan_out_burst_count": fan_out,
            "circular_flow_count": circular,
        },
        "concentration": {
            "sender_count_hhi": sender_count_hhi,
            "sender_volume_hhi_by_currency": volume_hhi,
            "top_senders": top_senders,
            "hhi_interpretation": "Descriptive concentration index on a 0–10,000 scale; not a compliance threshold.",
        },
        "network_intelligence": {
            "centrality_method": "weighted directed PageRank; damping 0.85; 35 iterations",
            "centrality": _network_centrality(analysed)[:20],
            "directed_relationship_count": len({(item["sender_account"], item["receiver_account"]) for item in analysed}),
            "unique_account_count": len({account for item in analysed for account in (item["sender_account"], item["receiver_account"])}),
        },
        "methodology": {
            "risk_model": "explainable_rules_v1_plus_temporal_baselines",
            "trend_clock": "UTC calendar day",
            "lookback_is_descriptive": True,
            "money_is_grouped_by_currency": True,
            "predictive_performance_claimed": False,
        },
    }


def build_account_profile(analysed: list[dict[str, Any]], account_id: str) -> dict[str, Any] | None:
    matching = [
        item for item in analysed
        if item["sender_account"].casefold() == account_id.casefold()
        or item["receiver_account"].casefold() == account_id.casefold()
    ]
    if not matching:
        return None
    canonical_id = account_id
    inbound = [item for item in matching if item["receiver_account"].casefold() == account_id.casefold()]
    outbound = [item for item in matching if item["sender_account"].casefold() == account_id.casefold()]
    counterparties: dict[str, dict[str, Any]] = {}
    for item in matching:
        counterparty = item["sender_account"] if item["receiver_account"].casefold() == account_id.casefold() else item["receiver_account"]
        entry = counterparties.setdefault(counterparty, {
            "account_id": counterparty, "inbound_count": 0, "outbound_count": 0,
            "transaction_count": 0, "risk_max": 0, "volume_by_currency": {},
        })
        if item["receiver_account"].casefold() == account_id.casefold():
            entry["inbound_count"] += 1
        else:
            entry["outbound_count"] += 1
        entry["transaction_count"] += 1
        entry["risk_max"] = max(entry["risk_max"], item["risk_score"])
        currency = item["currency"]
        entry["volume_by_currency"][currency] = entry["volume_by_currency"].get(currency, 0.0) + float(item["amount"])
    inbound_volume: Counter[str] = Counter()
    outbound_volume: Counter[str] = Counter()
    for item in inbound:
        inbound_volume[item["currency"]] += float(item["amount"])
    for item in outbound:
        outbound_volume[item["currency"]] += float(item["amount"])
    signals: Counter[str] = Counter()
    for item in matching:
        for signal in item.get("signals", []):
            signals[signal["code"]] += 1
    return {
        "account": {
            "id": canonical_id,
            "inbound_transactions": len(inbound),
            "outbound_transactions": len(outbound),
            "transaction_count": len(matching),
            "unique_counterparties": len(counterparties),
            "max_linked_risk": max((item["risk_score"] for item in matching), default=0),
            "average_linked_risk": round(sum(item["risk_score"] for item in matching) / len(matching), 2),
            "inbound_volume_by_currency": {key: round(value, 2) for key, value in inbound_volume.items()},
            "outbound_volume_by_currency": {key: round(value, 2) for key, value in outbound_volume.items()},
            "signal_occurrences": dict(signals.most_common()),
        },
        "counterparties": sorted(counterparties.values(), key=lambda item: (item["risk_max"], item["transaction_count"]), reverse=True)[:25],
        "recent_transactions": sorted(matching, key=lambda item: _time(item["occurred_at"]), reverse=True)[:50],
    }


def build_case_evidence_pack(
    case: dict[str, Any],
    analysed: list[dict[str, Any]],
    audit_events: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build a deterministic, self-checking evidence snapshot for an investigation case."""
    direct_ids = list(dict.fromkeys(case["transaction_ids"]))
    by_id = {item["id"]: item for item in analysed}
    direct = [by_id[transaction_id] for transaction_id in direct_ids if transaction_id in by_id]
    linked_ids = {
        related_id
        for item in direct
        for signal in item.get("signals", [])
        for related_id in signal.get("related_transaction_ids", [])
    }
    included_ids = set(direct_ids) | linked_ids
    included = [item for item in analysed if item["id"] in included_ids]
    accounts_seen = sorted({
        account
        for item in included
        for account in (item["sender_account"], item["receiver_account"])
    })
    account_evidence = []
    for account_id in accounts_seen[:100]:
        profile = build_account_profile(analysed, account_id)
        if profile:
            account_evidence.append({
                "account": profile["account"],
                "counterparties": profile["counterparties"][:10],
            })
    selected_audit = [
        event for event in audit_events
        if event["entity_id"] == case["id"] or event["entity_id"] in included_ids
    ]
    payload = {
        "case": case,
        "direct_transaction_ids": direct_ids,
        "linked_transaction_ids": sorted(linked_ids),
        "missing_transaction_ids": sorted(set(direct_ids) - set(by_id)),
        "transactions": included,
        "account_profiles": account_evidence,
        "account_profiles_truncated": len(accounts_seen) > 100,
        "network": build_network(included),
        "audit_events": selected_audit,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return {
        "manifest": {
            "format": "frail-case-evidence-v1",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "digest_algorithm": "SHA-256",
            "digest": digest,
            "direct_transaction_count": len(direct_ids),
            "included_transaction_count": len(included),
            "linked_evidence_count": len(linked_ids),
            "account_profile_count": len(account_evidence),
            "digest_scope": "evidence object only; manifest is excluded",
            "externally_signed": False,
        },
        "evidence": payload,
    }
