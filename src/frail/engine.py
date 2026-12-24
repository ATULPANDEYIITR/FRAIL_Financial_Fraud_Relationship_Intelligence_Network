"""Explainable, deterministic risk heuristics and account-network analysis.

These rules are triage signals for analysts, not proof of financial crime.
"""
from __future__ import annotations

from collections import Counter, defaultdict, deque
from datetime import datetime, timedelta, timezone
from statistics import median
from typing import Any


def _parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _path_exists(graph: dict[str, set[str]], start: str, target: str, max_depth: int = 4) -> bool:
    if start == target:
        return True
    queue: deque[tuple[str, int]] = deque([(start, 0)])
    visited = {start}
    while queue:
        node, depth = queue.popleft()
        if depth >= max_depth:
            continue
        for neighbor in graph.get(node, set()):
            if neighbor == target:
                return True
            if neighbor not in visited:
                visited.add(neighbor)
                queue.append((neighbor, depth + 1))
    return False


def analyse_transactions(
    transactions: list[dict[str, Any]], high_value_threshold: float = 25_000.0
) -> list[dict[str, Any]]:
    ordered = sorted(transactions, key=lambda item: (_parse_time(item["occurred_at"]), item["id"]))
    outgoing: dict[str, set[str]] = defaultdict(set)
    pair_seen: set[tuple[str, str]] = set()
    sender_times: dict[str, deque[datetime]] = defaultdict(deque)
    incoming_senders: dict[str, set[str]] = defaultdict(set)
    fanout_windows: dict[str, deque[tuple[datetime, str]]] = defaultdict(deque)
    fanin_windows: dict[str, deque[tuple[datetime, str]]] = defaultdict(deque)
    recent_incoming: dict[str, deque[tuple[datetime, float, str, str]]] = defaultdict(deque)
    sender_amount_history: dict[tuple[str, str], list[float]] = defaultdict(list)
    analysed: dict[str, dict[str, Any]] = {}

    for item in ordered:
        sender = item["sender_account"]
        receiver = item["receiver_account"]
        occurred_at = _parse_time(item["occurred_at"])
        signals: list[dict[str, Any]] = []
        score = 0

        def flag(code: str, label: str, points: int, explanation: str) -> None:
            nonlocal score
            score += points
            signals.append({"code": code, "label": label, "points": points, "explanation": explanation})

        if float(item["amount"]) >= high_value_threshold:
            flag("high_value", "High-value transfer", 30,
                 f"Amount is at or above the configured threshold of {high_value_threshold:,.0f}.")
        recent_window = sender_times[sender]
        while recent_window and occurred_at - recent_window[0] > timedelta(hours=1):
            recent_window.popleft()
        recent_count = len(recent_window) + 1
        if recent_count >= 4:
            flag("velocity", "Unusual transfer velocity", 20,
                 f"This account initiated {recent_count} transfers in a one-hour window.")
        pair = (sender.casefold(), receiver.casefold())
        if pair not in pair_seen:
            flag("new_counterparty", "New account relationship", 15,
                 "No earlier transfer between this sender and receiver appears in the available dataset.")
        amount = float(item["amount"])
        if amount >= 1_000 and amount % 1_000 == 0:
            flag("round_amount", "Round-amount transfer", 10,
                 "The amount is an exact multiple of 1,000; review in context rather than treating it as suspicious by itself.")
        if _path_exists(outgoing, receiver, sender):
            flag("circular_flow", "Potential circular flow", 25,
                 "Earlier transfers form a short path from the receiver back to the sender.")
        if len(incoming_senders[receiver] | {sender}) >= 4:
            flag("shared_counterparty", "High-connectivity recipient", 10,
                 "Including this transfer, the recipient has inbound activity from at least four distinct senders.")

        # Short-window fan-in / fan-out patterns are useful context, not proof of layering.
        outbound_window = fanout_windows[sender]
        while outbound_window and occurred_at - outbound_window[0][0] > timedelta(hours=1):
            outbound_window.popleft()
        unique_outbound = {account for _, account in outbound_window} | {receiver}
        if len(unique_outbound) >= 4:
            flag("fan_out_burst", "Rapid multi-recipient activity", 15,
                 f"This sender transferred to {len(unique_outbound)} distinct recipients within one hour.")

        inbound_window = fanin_windows[receiver]
        while inbound_window and occurred_at - inbound_window[0][0] > timedelta(hours=1):
            inbound_window.popleft()
        unique_inbound = {account for _, account in inbound_window} | {sender}
        if len(unique_inbound) >= 4:
            flag("fan_in_burst", "Rapid multi-sender aggregation", 15,
                 f"This recipient received transfers from {len(unique_inbound)} distinct senders within one hour.")

        # A rapid outflow following an inbound transfer can indicate pass-through behaviour.
        incoming_window = recent_incoming[sender]
        while incoming_window and occurred_at - incoming_window[0][0] > timedelta(minutes=30):
            incoming_window.popleft()
        matching_inflows = [
            event for event in incoming_window
            if event[2] == item["currency"] and amount * 0.8 <= event[1] <= amount * 1.25
        ]
        if matching_inflows:
            related_ids = [event[3] for event in matching_inflows[-3:]]
            flag("rapid_pass_through", "Rapid inbound-to-outbound movement", 20,
                 "A comparable amount arrived in this sender account within the previous 30 minutes; review the linked flow.",
            )
            signals[-1]["related_transaction_ids"] = related_ids

        # Robust sender baseline: median absolute deviation, requiring five prior samples.
        history = sender_amount_history[(sender.casefold(), item["currency"])]
        if len(history) >= 5:
            baseline = median(history)
            deviations = [abs(value - baseline) for value in history]
            mad = median(deviations)
            scale = max(mad, abs(baseline) * 0.05, 1.0)
            robust_z = 0.6745 * abs(amount - baseline) / scale
            if robust_z >= 4.0:
                flag("amount_outlier", "Unusual amount versus sender baseline", 15,
                     f"Amount differs materially from this sender's prior {len(history)} same-currency transfers "
                     f"(median {baseline:,.2f}; robust deviation {robust_z:.1f}).")

        score = min(score, 100)
        item_result = dict(item)
        item_result.update({
            "risk_score": score,
            "risk_level": "high" if score >= 70 else "medium" if score >= 40 else "low",
            "signals": signals,
        })
        analysed[item["id"]] = item_result
        outgoing[sender].add(receiver)
        pair_seen.add(pair)
        sender_times[sender].append(occurred_at)
        fanout_windows[sender].append((occurred_at, receiver))
        fanin_windows[receiver].append((occurred_at, sender))
        recent_incoming[receiver].append((occurred_at, amount, item["currency"], item["id"]))
        sender_amount_history[(sender.casefold(), item["currency"])].append(amount)
        incoming_senders[receiver].add(sender)

    return sorted(analysed.values(), key=lambda item: (_parse_time(item["occurred_at"]), item["id"]), reverse=True)


def build_network(analysed: list[dict[str, Any]]) -> dict[str, Any]:
    nodes: dict[str, dict[str, Any]] = {}
    edges: dict[tuple[str, str], dict[str, Any]] = {}
    for item in analysed:
        source, target = item["sender_account"], item["receiver_account"]
        for account in (source, target):
            node = nodes.setdefault(account, {
                "id": account, "label": account, "connections": 0,
                "transaction_count": 0, "total_volume": 0.0, "volume_by_currency": {}, "max_risk": 0,
            })
            node["transaction_count"] += 1
            node["total_volume"] += float(item["amount"])
            node["volume_by_currency"][item["currency"]] = node["volume_by_currency"].get(item["currency"], 0.0) + float(item["amount"])
            node["max_risk"] = max(node["max_risk"], item["risk_score"])
        key = (source, target)
        edge = edges.setdefault(key, {
            "source": source, "target": target, "count": 0,
            "total_volume": 0.0, "volume_by_currency": {}, "max_risk": 0,
        })
        edge["count"] += 1
        edge["total_volume"] += float(item["amount"])
        edge["volume_by_currency"][item["currency"]] = edge["volume_by_currency"].get(item["currency"], 0.0) + float(item["amount"])
        edge["max_risk"] = max(edge["max_risk"], item["risk_score"])

    undirected: dict[str, set[str]] = defaultdict(set)
    for source, target in edges:
        undirected[source].add(target)
        undirected[target].add(source)
    components: list[list[str]] = []
    visited: set[str] = set()
    for account in nodes:
        if account in visited:
            continue
        stack = [account]
        component: list[str] = []
        visited.add(account)
        while stack:
            current = stack.pop()
            component.append(current)
            for neighbor in undirected[current]:
                if neighbor not in visited:
                    visited.add(neighbor)
                    stack.append(neighbor)
        components.append(component)
    degree = Counter({account: len(undirected[account]) for account in nodes})
    for account, node in nodes.items():
        node["connections"] = degree[account]
        node["volume_by_currency"] = {key: round(value, 2) for key, value in node["volume_by_currency"].items()}
        node["total_volume"] = round(node["total_volume"], 2) if len(node["volume_by_currency"]) <= 1 else None
    for edge in edges.values():
        edge["volume_by_currency"] = {key: round(value, 2) for key, value in edge["volume_by_currency"].items()}
        edge["total_volume"] = round(edge["total_volume"], 2) if len(edge["volume_by_currency"]) <= 1 else None
    return {
        "nodes": sorted(nodes.values(), key=lambda item: item["connections"], reverse=True),
        "edges": sorted(edges.values(), key=lambda item: item["count"], reverse=True),
        "component_count": len(components),
        "largest_component": max((len(component) for component in components), default=0),
    }


def build_summary(analysed: list[dict[str, Any]], network: dict[str, Any], alert_threshold: int = 40) -> dict[str, Any]:
    volume_by_currency: dict[str, float] = defaultdict(float)
    high_risk_by_currency: dict[str, float] = defaultdict(float)
    flagged = [item for item in analysed if item["risk_score"] >= alert_threshold]
    high = [item for item in analysed if item["risk_level"] == "high"]
    for item in analysed:
        volume_by_currency[item["currency"]] += float(item["amount"])
    for item in high:
        high_risk_by_currency[item["currency"]] += float(item["amount"])
    volume_by_currency = {key: round(value, 2) for key, value in volume_by_currency.items()}
    high_risk_by_currency = {key: round(value, 2) for key, value in high_risk_by_currency.items()}
    single_currency = next(iter(volume_by_currency)) if len(volume_by_currency) == 1 else None
    return {
        "total_transactions": len(analysed),
        "total_volume": volume_by_currency.get(single_currency) if single_currency else None,
        "total_volume_by_currency": volume_by_currency,
        "currency_count": len(volume_by_currency),
        "flagged_transactions": len(flagged),
        "high_risk_transactions": len(high),
        "high_risk_exposure": high_risk_by_currency.get(single_currency) if single_currency else None,
        "high_risk_exposure_by_currency": high_risk_by_currency,
        "accounts_observed": len(network["nodes"]),
        "network_components": network["component_count"],
        "risk_distribution": {
            "low": sum(item["risk_level"] == "low" for item in analysed),
            "medium": sum(item["risk_level"] == "medium" for item in analysed),
            "high": len(high),
        },
        "alert_threshold": alert_threshold,
        "model_type": "explainable_rules_v1",
    }
