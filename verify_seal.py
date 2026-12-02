"""Offline Auctor SEAL verifier.

Usage:
    python verify_seal.py receipt.json trusted-public-key.json

The trusted key file must be obtained through a channel the verifier trusts.
A public key embedded in a receipt is convenient for inspection, but is not
itself proof that the key belongs to Auctor.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from seal import verify_seal


def main() -> int:
    if len(sys.argv) != 3:
        print("Usage: python verify_seal.py receipt.json trusted-public-key.json", file=sys.stderr)
        return 2
    try:
        receipt = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
        trusted = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
        public_key = trusted["public_key"]
        key_id = trusted["key_id"]
        verdict = verify_seal(receipt, public_key, key_id)
    except Exception as exc:
        print(f"Could not verify this receipt: {exc}", file=sys.stderr)
        return 2

    print(f"Receipt format: {receipt.get('format', 'unknown')}")
    print(f"Receipt ID: {receipt.get('body', {}).get('receipt_id', 'unknown')}")
    print(f"Body hash: {'VALID' if verdict['hash_valid'] else 'INVALID'}")
    print(f"Ed25519 signature: {'VALID' if verdict['signature_valid'] else 'INVALID'}")
    digest_ok = verdict.get("assessment_digest_valid")
    if digest_ok is not None:
        print(f"Assessment digest: {'VALID' if digest_ok else 'INVALID'} ({receipt['body']['reproducibility']['assessment_digest']})")
    print(f"Overall: {'VERIFIED' if verdict['valid'] else 'NOT VERIFIED'}")
    return 0 if verdict["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
