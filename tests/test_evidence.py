from __future__ import annotations

import json

from src.frail.evidence import digest_evidence, verify_evidence_pack


def pack_for(evidence):
    complete_evidence = {
        "direct_transaction_ids": [],
        "transactions": [],
        "linked_transaction_ids": [],
        "account_profiles": [],
        **evidence,
    }
    return {
        "manifest": {
            "format": "frail-case-evidence-v1",
            "digest_algorithm": "SHA-256",
            "digest": digest_evidence(complete_evidence),
            "digest_scope": "evidence object only; manifest is excluded",
            "direct_transaction_count": len(complete_evidence["direct_transaction_ids"]),
            "included_transaction_count": len(complete_evidence["transactions"]),
            "linked_evidence_count": len(complete_evidence["linked_transaction_ids"]),
            "account_profile_count": len(complete_evidence["account_profiles"]),
            "externally_signed": False,
        },
        "evidence": complete_evidence,
    }


def test_evidence_pack_verifier_accepts_valid_canonical_digest():
    pack = pack_for({"case": {"id": "case-1"}, "transactions": [{"id": "tx-1", "amount": 125.5}]})
    result = verify_evidence_pack(pack)
    assert result["valid"] is True
    assert result["algorithm"] == "SHA-256"
    assert result["externally_signed"] is False


def test_evidence_pack_verifier_detects_modified_evidence():
    pack = pack_for({"case": {"id": "case-1"}, "transactions": []})
    pack["evidence"]["case"]["id"] = "case-modified"
    result = verify_evidence_pack(pack)
    assert result["valid"] is False
    assert result["expected_digest"] != result["actual_digest"]


def test_evidence_pack_verifier_rejects_invalid_manifests():
    assert verify_evidence_pack([])["valid"] is False
    assert verify_evidence_pack({"manifest": {}, "evidence": {}})["valid"] is False
    assert verify_evidence_pack({
        "manifest": {"format": "frail-case-evidence-v1", "digest_algorithm": "SHA-256", "digest": "z" * 64},
        "evidence": {},
    })["valid"] is False


def test_evidence_pack_verifier_cli_returns_success_for_valid_pack(tmp_path):
    import subprocess
    import sys

    evidence = {"case": {"id": "cli-case"}, "transactions": []}
    path = tmp_path / "evidence.json"
    path.write_text(json.dumps(pack_for(evidence)), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "scripts/verify_evidence.py", str(path)],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0
    assert "VALID:" in result.stdout


def test_evidence_pack_verifier_cli_fails_for_tampered_pack(tmp_path):
    import subprocess
    import sys

    pack = pack_for({"case": {"id": "cli-case"}, "transactions": []})
    pack["evidence"]["case"]["id"] = "tampered"
    path = tmp_path / "tampered.json"
    path.write_text(json.dumps(pack), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "scripts/verify_evidence.py", str(path)],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 1
    assert "INVALID:" in result.stderr


def test_evidence_pack_verifier_rejects_tampered_manifest_counts_and_signature_claims():
    pack = pack_for({"case": {"id": "case-1"}, "transactions": [], "direct_transaction_ids": [],
                     "linked_transaction_ids": [], "account_profiles": []})
    pack["manifest"]["included_transaction_count"] = 99
    assert "included_transaction_count" in verify_evidence_pack(pack)["reason"]

    pack = pack_for({"case": {"id": "case-1"}, "transactions": [], "direct_transaction_ids": [],
                     "linked_transaction_ids": [], "account_profiles": []})
    pack["manifest"]["externally_signed"] = True
    assert verify_evidence_pack(pack)["valid"] is False


def test_evidence_pack_verifier_rejects_wrong_digest_scope():
    pack = pack_for({"case": {"id": "case-1"}, "transactions": [], "direct_transaction_ids": [],
                     "linked_transaction_ids": [], "account_profiles": []})
    pack["manifest"]["digest_scope"] = "manifest and evidence"
    assert verify_evidence_pack(pack)["valid"] is False


def test_evidence_pack_verifier_rejects_malformed_evidence_arrays():
    pack = pack_for({"case": {"id": "case-1"}, "transactions": [], "direct_transaction_ids": [],
                     "linked_transaction_ids": [], "account_profiles": []})
    pack["evidence"]["transactions"] = None
    assert verify_evidence_pack(pack)["valid"] is False


def test_evidence_pack_verifier_requires_integer_manifest_counts():
    pack = pack_for({"case": {"id": "case-1"}, "transactions": [], "direct_transaction_ids": [],
                     "linked_transaction_ids": [], "account_profiles": []})
    pack["manifest"]["included_transaction_count"] = False
    assert verify_evidence_pack(pack)["valid"] is False
