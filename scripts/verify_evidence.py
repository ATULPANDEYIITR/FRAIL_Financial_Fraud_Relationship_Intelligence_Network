"""Verify a downloaded FRAIL case evidence JSON file without the live API.

Usage:
    python scripts/verify_evidence.py path/to/FRAIL-case-evidence.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Make the repository root importable when this file is executed directly.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.frail.evidence import verify_evidence_pack  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify a FRAIL case evidence SHA-256 digest.")
    parser.add_argument("evidence_file", type=Path, help="Downloaded case evidence JSON file.")
    args = parser.parse_args()

    try:
        pack = json.loads(args.evidence_file.read_text(encoding="utf-8"))
    except OSError as exc:
        print(f"Unable to read evidence file: {exc}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"Evidence file is not valid JSON: {exc}", file=sys.stderr)
        return 2

    result = verify_evidence_pack(pack)
    if result["valid"]:
        print(f"VALID: {result['reason']}")
        print(f"SHA-256: {result['actual_digest']}")
        if not result.get("externally_signed", False):
            print("NOTICE: This digest is not a digital signature or independent provenance proof.")
        return 0

    print(f"INVALID: {result['reason']}", file=sys.stderr)
    if result.get("expected_digest"):
        print(f"Expected: {result['expected_digest']}", file=sys.stderr)
        print(f"Actual:   {result['actual_digest']}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
