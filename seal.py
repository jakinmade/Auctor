"""Auctor SEAL: de-identified, integrity-protected assessment receipt.

This implementation is independently specified for Auctor. It does not import
or depend on Neverheld. The service receives only the minimised control contract
and never receives the original configuration file.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import uuid
from datetime import datetime, timezone
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


SEAL_FORMAT = "auctor-seal/1"
# Identifies the assessment rules that produced a receipt. Bump it whenever a rule,
# wording or threshold changes, so equal digests always mean "same rules, same facts".
ASSESSMENT_RULES_VERSION = "auctor-assurance-rules/2"
ASSESSMENT_DIGEST_COVERS = ["format", "rules_version", "subject", "assessment"]
def seal_key_id() -> str:
    return os.getenv("AUCTOR_SEAL_KEY_ID", "auctor-seal-ed25519-1").strip() or "auctor-seal-ed25519-1"

SEAL_LIMITS = [
    "The original source file is processed in the user's browser and is not sent to Auctor.",
    "Auctor receives only the de-identified control fields listed in this receipt.",
    "The redaction counts are calculated in the browser and are reported as browser-generated evidence.",
    "A manual snapshot is not proof of the live agent configuration or the identity of its collector.",
    "The receipt records the assessment of the submitted de-identified facts; it is not a certification that an agent is safe.",
    "Auctor does not apply the proposed corrections. An authorised owner must approve and perform any change.",
]


def canonical_json(value: Any) -> bytes:
    """Stable UTF-8 JSON encoding used for hashes and signatures."""
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def assessment_digest(body: dict) -> str:
    """Fingerprint of what was assessed and what was found.

    It leaves out the receipt ID, issue time, privacy summary and evidence notes,
    so the same de-identified facts assessed under the same rules always give the
    same digest. Anyone can re-run an assessment and compare digests.
    """
    scope = {
        "format": body["format"],
        "rules_version": body["reproducibility"]["rules_version"],
        "subject": body["subject"],
        "assessment": body["assessment"],
    }
    return hashlib.sha256(canonical_json(scope)).hexdigest()


def digest_body(body: dict) -> str:
    return hashlib.sha256(canonical_json(body)).hexdigest()


def _private_key() -> Ed25519PrivateKey | None:
    encoded = os.getenv("AUCTOR_SEAL_PRIVATE_KEY_B64", "").strip()
    if not encoded:
        return None
    try:
        raw = base64.b64decode(encoded, validate=True)
    except Exception as exc:
        raise RuntimeError("AUCTOR_SEAL_PRIVATE_KEY_B64 is not valid base64.") from exc
    if len(raw) != 32:
        raise RuntimeError("AUCTOR_SEAL_PRIVATE_KEY_B64 must decode to a 32-byte Ed25519 seed.")
    return Ed25519PrivateKey.from_private_bytes(raw)


def public_key_b64() -> str | None:
    private = _private_key()
    if private is None:
        return None
    raw = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return base64.b64encode(raw).decode("ascii")


def signing_status() -> dict:
    configured = _private_key() is not None
    return {
        "configured": configured,
        "algorithm": "Ed25519",
        "key_id": seal_key_id() if configured else None,
        "status": "READY" if configured else "HASH_ONLY_DEMO",
    }


def issue_seal(
    report: dict,
    *,
    environment: str,
    agent_status: str,
    mandate_status: str,
    redactions: list[dict],
    dropped_field_count: int,
    assessment_basis: str = "BROWSER_LOCAL_MINIMISATION",
    demonstration: bool = False,
    now: datetime | None = None,
) -> dict:
    """Issue a SEAL without retaining the input or assessment."""
    now = now or datetime.now(timezone.utc)
    findings = [
        {
            "rule_id": item["rule_id"],
            "relates_to": list(item.get("relates_to", [])),
            "severity": item["severity"],
            "title": item["title"],
            "explanation": item["explanation"],
            "potential_impact": item["potential_impact"],
            "recommended_correction": item["recommended_correction"],
            "verify_after_change": item["verify_after_change"],
        }
        for item in report.get("findings", [])
    ]
    observations = [
        {"control": item["control"], "detail": item["detail"]}
        for item in report.get("control_observations", [])
    ]
    body = {
        "format": SEAL_FORMAT,
        "receipt_id": str(uuid.uuid4()),
        "issuer": "Auctor",
        "purpose": "SYNTHETIC_DEMONSTRATION_ONLY" if demonstration else "DE-IDENTIFIED_AGENT_ASSURANCE",
        "demonstration": {
            "is_demo": demonstration,
            "label": "SYNTHETIC DEMONSTRATION ONLY" if demonstration else None,
        },
        "issued_at": now.isoformat(),
        "subject": {
            "agent_reference": "AGENT-01",
            "environment": environment,
            "observed_status": agent_status,
            "mandate_status": mandate_status,
        },
        "assessment": {
            "stage": report.get("assessment_stage", "LIVE"),
            "basis": assessment_basis,
            "status": report.get("assessment_status", "UNKNOWN"),
            "evidence_status": report.get("evidence_status", "UNVERIFIED"),
            "finding_count": len(findings),
            "severity_counts": report.get("severity_counts", {}),
            "findings": findings,
            "positive_controls": observations,
            "remediation_policy": "GUIDANCE_ONLY",
        },
        "privacy": {
            "processing_model": "BROWSER_LOCAL_MINIMISATION",
            "original_file_transmitted": False,
            "agent_and_owner_names_transmitted": False,
            "tool_and_connector_names_transmitted": False,
            "tenant_account_and_resource_identifiers_transmitted": False,
            "credentials_tokens_and_free_text_transmitted": False,
            "raw_configuration_retained_by_auctor_application": False,
            "retention": "NO_APPLICATION_PERSISTENCE",
            "redaction_summary_source": "BROWSER_GENERATED",
            "redactions": redactions,
            "dropped_unknown_fields": dropped_field_count,
            "fields_received": [
                "environment category",
                "agent operating status",
                "mandate status and days to expiry",
                "approved action categories",
                "tool access levels and action categories",
                "resource scope classification",
                "approval mode",
                "accountable-owner-present flag",
                "audit-signing-enabled flag",
            ],
        },
        "evidence": {
            "source_type": assessment_basis,
            "live_platform_connection": False,
            "collector_identity": "NOT_ESTABLISHED",
            "runtime_configuration_authenticity": "NOT_VERIFIED",
            "session_attestation": "NOT_PROVIDED",
        },
        "limits": SEAL_LIMITS,
        "reproducibility": {
            "rules_version": ASSESSMENT_RULES_VERSION,
            "assessment_digest": None,
            "digest_covers": ASSESSMENT_DIGEST_COVERS,
            "statement": "Re-assessing the same de-identified facts under the same rules version gives the same assessment digest.",
        },
    }
    body["reproducibility"]["assessment_digest"] = assessment_digest(body)
    integrity = {
        "algorithm": "SHA-256",
        "body_hash": digest_body(body),
        "canonicalisation": "AUCTOR-CANONICAL-JSON/1",
    }
    signed_message = canonical_json({"body": body, "integrity": integrity})
    private = _private_key()
    if private is None:
        signature = {
            "status": "NOT_CONFIGURED",
            "algorithm": "Ed25519",
            "key_id": None,
            "value": None,
            "public_key": None,
        }
    else:
        signature = {
            "status": "SIGNED",
            "algorithm": "Ed25519",
            "key_id": seal_key_id(),
            "value": base64.b64encode(private.sign(signed_message)).decode("ascii"),
            "public_key": public_key_b64(),
        }
    return {
        "format": SEAL_FORMAT,
        "body": body,
        "integrity": integrity,
        "signature": signature,
    }



def verify_seal(
    receipt: dict,
    trusted_public_key_b64: str,
    trusted_key_id: str,
) -> dict:
    """Verify a receipt against a separately trusted Auctor key and key ID."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    try:
        body = receipt["body"]
        integrity = receipt["integrity"]
        signature = receipt["signature"]
        expected_hash = digest_body(body)
        hash_valid = (
            integrity.get("algorithm") == "SHA-256"
            and integrity.get("body_hash") == expected_hash
            and integrity.get("canonicalisation") == "AUCTOR-CANONICAL-JSON/1"
        )
        encoded_key = base64.b64decode(trusted_public_key_b64, validate=True)
        encoded_signature = base64.b64decode(signature["value"], validate=True)
        if len(encoded_key) != 32 or len(encoded_signature) != 64:
            return {"valid": False, "hash_valid": hash_valid, "signature_valid": False}
        key_matches = (
            signature.get("key_id") == trusted_key_id
            and signature.get("public_key") == trusted_public_key_b64
        )
        public_key = Ed25519PublicKey.from_public_bytes(encoded_key)
        public_key.verify(encoded_signature, canonical_json({"body": body, "integrity": integrity}))
        signature_valid = (
            signature.get("algorithm") == "Ed25519"
            and signature.get("status") == "SIGNED"
            and key_matches
        )
        # Receipts issued before the digest existed carry no reproducibility block: report None, not a failure.
        repro = body.get("reproducibility")
        digest_valid = None if repro is None else repro.get("assessment_digest") == assessment_digest(body)
        return {
            "valid": bool(hash_valid and signature_valid and digest_valid is not False),
            "hash_valid": hash_valid, "signature_valid": signature_valid,
            "assessment_digest_valid": digest_valid,
        }
    except (KeyError, TypeError, ValueError, InvalidSignature):
        return {"valid": False, "hash_valid": False, "signature_valid": False}


def compare_seals(before: dict, after: dict) -> dict:
    """Compare two receipts for the same agent: which findings were fixed, which remain, which are new.

    Deterministic: the same pair always gives the same comparison and digest. Each receipt's
    body hash is re-checked first, so an edited receipt cannot be compared as if it were genuine.
    """
    def checked(receipt: dict, label: str) -> dict:
        body = receipt["body"]
        if receipt.get("integrity", {}).get("body_hash") != digest_body(body):
            raise ValueError(f"The {label} receipt has been altered: its hash does not match.")
        return body

    b, a = checked(before, "before"), checked(after, "after")
    from collections import Counter
    key = lambda f: (f["rule_id"], f["severity"], f["title"], f["explanation"])
    bc = Counter(key(f) for f in b["assessment"]["findings"])
    ac = Counter(key(f) for f in a["assessment"]["findings"])
    pick = lambda counter: [{"rule_id": k[0], "severity": k[1], "title": k[2], "explanation": k[3], "count": n}
                            for k, n in sorted(counter.items()) if n > 0]
    resolved, still_open, new = bc - ac, bc & ac, ac - bc
    result = {
        "format": "auctor-seal-comparison/1",
        "before": {"receipt_id": b["receipt_id"], "issued_at": b["issued_at"],
                   "assessment_digest": (b.get("reproducibility") or {}).get("assessment_digest")},
        "after": {"receipt_id": a["receipt_id"], "issued_at": a["issued_at"],
                  "assessment_digest": (a.get("reproducibility") or {}).get("assessment_digest")},
        "same_environment": b["subject"]["environment"] == a["subject"]["environment"],
        "resolved": pick(resolved),
        "still_open": pick(still_open),
        "new": pick(new),
    }
    result["summary"] = {k: sum(i["count"] for i in result[k]) for k in ("resolved", "still_open", "new")}
    result["comparison_digest"] = hashlib.sha256(canonical_json(result)).hexdigest()
    result["limits"] = "Compares two de-identified receipts. It does not prove both describe the same deployed agent."
    return result
