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
        "externally_signed": bool(manifest.get("externally_signed", False)),
    }
