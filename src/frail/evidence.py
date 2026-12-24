"""Canonical digest and verification helpers for FRAIL case evidence packs."""
from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any

EVIDENCE_FORMAT = "frail-case-evidence-v1"


def canonical_evidence_bytes(evidence: dict[str, Any]) -> bytes:
    """Serialize the evidence object exactly as the manifest hashing contract requires."""
    canonical = json.dumps(
        evidence,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )
    return canonical.encode("utf-8")


def digest_evidence(evidence: dict[str, Any]) -> str:
    """Return the SHA-256 digest of canonical evidence JSON."""
    return hashlib.sha256(canonical_evidence_bytes(evidence)).hexdigest()


def verify_evidence_pack(pack: Any) -> dict[str, Any]:
    """Validate pack shape and compare its stored digest with a fresh calculation."""
    if not isinstance(pack, dict):
        return {"valid": False, "reason": "Evidence pack root must be a JSON object."}
    manifest = pack.get("manifest")
    evidence = pack.get("evidence")
    if not isinstance(manifest, dict) or not isinstance(evidence, dict):
        return {"valid": False, "reason": "Pack must contain manifest and evidence JSON objects."}
    if manifest.get("format") != EVIDENCE_FORMAT:
        return {"valid": False, "reason": "Unsupported evidence pack format."}
    if manifest.get("digest_algorithm") != "SHA-256":
        return {"valid": False, "reason": "Unsupported digest algorithm."}
    if manifest.get("digest_scope") != "evidence object only; manifest is excluded":
        return {"valid": False, "reason": "Unsupported evidence digest scope."}
    if manifest.get("externally_signed") is not False:
        return {"valid": False, "reason": "This evidence format is unsigned; external signatures are not supported."}
    list_fields = (
        "direct_transaction_ids", "transactions", "linked_transaction_ids", "account_profiles"
    )
    for field in list_fields:
        if not isinstance(evidence.get(field), list):
            return {"valid": False, "reason": f"Evidence field {field} must be a JSON array."}
    expected_counts = {
        "direct_transaction_count": len(evidence["direct_transaction_ids"]),
        "included_transaction_count": len(evidence["transactions"]),
        "linked_evidence_count": len(evidence["linked_transaction_ids"]),
        "account_profile_count": len(evidence["account_profiles"]),
    }
    for field, expected_count in expected_counts.items():
        recorded_count = manifest.get(field)
        if type(recorded_count) is not int or recorded_count != expected_count:
            return {"valid": False, "reason": f"Manifest field {field} does not match the evidence object."}
    expected = manifest.get("digest")
    if not isinstance(expected, str) or len(expected) != 64:
        return {"valid": False, "reason": "Manifest digest must be a 64-character SHA-256 hex string."}
    try:
        int(expected, 16)
    except ValueError:
        return {"valid": False, "reason": "Manifest digest contains non-hexadecimal characters."}
    actual = digest_evidence(evidence)
    valid = hmac.compare_digest(expected.lower(), actual)
    return {
        "valid": valid,
        "reason": "Digest matches the evidence object." if valid else "Digest mismatch: the evidence object has changed.",
        "expected_digest": expected.lower(),
        "actual_digest": actual,
        "format": EVIDENCE_FORMAT,
        "algorithm": "SHA-256",
        "externally_signed": False,
    }
