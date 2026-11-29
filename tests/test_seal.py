import base64
import os
import unittest
from datetime import datetime, timezone

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from seal import issue_seal, verify_seal, signing_status


class SealTests(unittest.TestCase):
    def setUp(self):
        self.previous_key = os.environ.get("AUCTOR_SEAL_PRIVATE_KEY_B64")
        self.previous_id = os.environ.get("AUCTOR_SEAL_KEY_ID")
        private = Ed25519PrivateKey.generate()
        raw = private.private_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PrivateFormat.Raw,
            encryption_algorithm=serialization.NoEncryption(),
        )
        os.environ["AUCTOR_SEAL_PRIVATE_KEY_B64"] = base64.b64encode(raw).decode("ascii")
        os.environ["AUCTOR_SEAL_KEY_ID"] = "test-key-001"

    def tearDown(self):
        if self.previous_key is None:
            os.environ.pop("AUCTOR_SEAL_PRIVATE_KEY_B64", None)
        else:
            os.environ["AUCTOR_SEAL_PRIVATE_KEY_B64"] = self.previous_key
        if self.previous_id is None:
            os.environ.pop("AUCTOR_SEAL_KEY_ID", None)
        else:
            os.environ["AUCTOR_SEAL_KEY_ID"] = self.previous_id

    def sample_report(self):
        return {
            "assessment_status": "PROVISIONAL_FINDINGS",
            "evidence_status": "UNVERIFIED_OR_STALE",
            "severity_counts": {"critical": 1, "high": 0, "medium": 1},
            "findings": [{
                "rule_id": "TOOL_OUTSIDE_MANDATE",
                "severity": "critical",
                "title": "A tool sits outside the approved mandate",
                "explanation": "The enabled tool TOOL-001 is not in the approved action list.",
                "potential_impact": "The agent may have capabilities its delegator did not approve.",
                "recommended_correction": "Remove or narrow the unapproved capability.",
                "verify_after_change": "Capture a fresh snapshot and rerun the assessment.",
            }],
            "control_observations": [{
                "control": "READ_ONLY_CAPABILITY",
                "detail": "TOOL-002 is configured as read-only."
            }],
        }

    def test_receipt_is_signed_and_verifies(self):
        receipt = issue_seal(
            self.sample_report(),
            environment="staging",
            agent_status="active",
            mandate_status="unknown",
            redactions=[{"category": "agent_identity", "count": 2, "method": "replaced"}],
            dropped_field_count=3,
            now=datetime(2026, 11, 29, tzinfo=timezone.utc),
        )
        self.assertEqual(receipt["signature"]["status"], "SIGNED")
        public_key = signing_status()
        self.assertTrue(public_key["configured"])
        from seal import public_key_b64
        verdict = verify_seal(receipt, public_key_b64(), "test-key-001")
        self.assertTrue(verdict["valid"])
        self.assertTrue(verdict["hash_valid"])
        self.assertTrue(verdict["signature_valid"])

    def test_tampered_receipt_does_not_verify(self):
        receipt = issue_seal(
            self.sample_report(),
            environment="staging",
            agent_status="active",
            mandate_status="unknown",
            redactions=[],
            dropped_field_count=0,
        )
        receipt["body"]["assessment"]["status"] = "NO_FINDINGS_DETECTED"
        from seal import public_key_b64
        verdict = verify_seal(receipt, public_key_b64(), "test-key-001")
        self.assertFalse(verdict["valid"])

    def test_receipt_with_wrong_trusted_key_id_is_not_verified(self):
        receipt = issue_seal(
            self.sample_report(),
            environment="staging",
            agent_status="active",
            mandate_status="unknown",
            redactions=[],
            dropped_field_count=0,
        )
        from seal import public_key_b64
        verdict = verify_seal(receipt, public_key_b64(), "different-key-id")
        self.assertFalse(verdict["valid"])
        self.assertFalse(verdict["signature_valid"])

    def test_seal_contains_no_original_agent_or_resource_names(self):
        report = self.sample_report()
        receipt = issue_seal(
            report,
            environment="staging",
            agent_status="active",
            mandate_status="unknown",
            redactions=[
                {"category": "agent_identity", "count": 1, "method": "replaced"},
                {"category": "tool_and_connector_names", "count": 2, "method": "replaced"},
            ],
            dropped_field_count=4,
        )
        serialised = str(receipt)
        self.assertNotIn("secret-agent-name", serialised)
        self.assertNotIn("customer-account-9384", serialised)
        self.assertNotIn("Bearer ", serialised)
        self.assertEqual(receipt["body"]["subject"]["agent_reference"], "AGENT-01")
        self.assertFalse(receipt["body"]["privacy"]["original_file_transmitted"])


if __name__ == "__main__":
    unittest.main()
