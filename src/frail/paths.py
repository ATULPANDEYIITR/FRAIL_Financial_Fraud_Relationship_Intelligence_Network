"""Bounded shortest-path exploration over observed directed transactions."""
from __future__ import annotations

from collections import defaultdict, deque
from typing import Any


def find_shortest_observed_path(
    analysed: list[dict[str, Any]],
    source: str,
    target: str,
    max_depth: int = 4,
    evidence_limit: int = 10,
) -> dict[str, Any]:
    """Find one deterministic shortest directed path using only observed transfer edges.

    Account identifiers are matched case-insensitively. The search is O(V + E)
    over the supplied, bounded transaction sample. It does not infer missing edges.
    """
    if not 1 <= max_depth <= 6:
        raise ValueError("max_depth must be between 1 and 6")
    if evidence_limit < 1:
        raise ValueError("evidence_limit must be positive")

    source_key = source.casefold()
    target_key = target.casefold()
    if source_key == target_key:
        return {
            "found": False,
            "reason": "Source and target must be different accounts.",
            "source": source,
            "target": target,
            "max_depth": max_depth,
            "path": [],
            "edges": [],
            "hop_count": 0,
        }

    labels: dict[str, str] = {}
    adjacency: dict[str, set[str]] = defaultdict(set)
    edge_records: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)

    for item in analysed:
        sender = item["sender_account"]
        receiver = item["receiver_account"]
        sender_key = sender.casefold()
        receiver_key = receiver.casefold()
        labels.setdefault(sender_key, sender)
        labels.setdefault(receiver_key, receiver)
        adjacency[sender_key].add(receiver_key)
        edge_records[(sender_key, receiver_key)].append(item)

    if source_key not in labels:
        reason = "Source account was not observed in the transaction dataset."
    elif target_key not in labels:
        reason = "Target account was not observed in the transaction dataset."
    else:
        reason = ""

    if reason:
        return {
            "found": False,
            "reason": reason,
            "source": source,
            "target": target,
            "max_depth": max_depth,
            "path": [],
            "edges": [],
            "hop_count": 0,
            "accounts_explored": 0,
        }

    queue: deque[tuple[str, int]] = deque([(source_key, 0)])
    parent: dict[str, str | None] = {source_key: None}
    reached = False

    while queue:
        current, depth = queue.popleft()
        if current == target_key:
            reached = True
            break
        if depth >= max_depth:
            continue
        for neighbor in sorted(adjacency.get(current, set())):
            if neighbor in parent:
                continue
            parent[neighbor] = current
            queue.append((neighbor, depth + 1))
            if neighbor == target_key:
                reached = True
                break
        if reached:
            break

    if not reached:
        return {
            "found": False,
            "reason": f"No directed path was found within {max_depth} hops.",
            "source": labels[source_key],
            "target": labels[target_key],
            "max_depth": max_depth,
            "path": [],
            "edges": [],
            "hop_count": 0,
            "accounts_explored": len(parent),
        }

    path_keys: list[str] = []
    cursor: str | None = target_key
    while cursor is not None:
        path_keys.append(cursor)
        cursor = parent[cursor]
    path_keys.reverse()

    path_edges: list[dict[str, Any]] = []
    for left, right in zip(path_keys, path_keys[1:], strict=True):
        records = edge_records[(left, right)]
        volumes: dict[str, float] = defaultdict(float)
        for record in records:
            volumes[record["currency"]] += float(record["amount"])
        newest = sorted(
            records,
            key=lambda item: (item["occurred_at"], item["id"]),
            reverse=True,
        )
        scores = [int(record.get("risk_score", 0)) for record in records]
        path_edges.append({
            "source": labels[left],
            "target": labels[right],
            "transaction_count": len(records),
            "volume_by_currency": {key: round(value, 2) for key, value in sorted(volumes.items())},
            "total_volume": round(sum(volumes.values()), 2) if len(volumes) == 1 else None,
            "max_risk_score": max(scores, default=0),
            "average_risk_score": round(sum(scores) / len(scores), 2) if scores else 0.0,
            "latest_transaction_at": newest[0]["occurred_at"] if newest else None,
            "transaction_ids": [record["id"] for record in newest[:evidence_limit]],
            "transaction_ids_truncated": len(records) > evidence_limit,
        })

    resolved_path = [labels[key] for key in path_keys]
    return {
        "found": True,
        "reason": "Shortest observed directed path found.",
        "source": resolved_path[0],
        "target": resolved_path[-1],
        "max_depth": max_depth,
        "path": resolved_path,
        "hop_count": len(path_edges),
        "edges": path_edges,
        "accounts_explored": len(parent),
        "method": "breadth-first search over observed directed sender-to-receiver edges",
        "interpretation": "A path is a sequence of recorded transfers, not proof of common control, intent, or coordination.",
    }
