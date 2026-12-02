import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

import main


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.original_path = main.DB_PATH
        main.DB_PATH = Path(self.tempdir.name) / "test.sqlite3"
        main.initialise_db()
        self.client = TestClient(main.app)

    def tearDown(self):
        self.client.close()
        main.DB_PATH = self.original_path
        self.tempdir.cleanup()

    def test_health(self):
        response = self.client.get("/api/v1/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_dashboard_is_labelled_demo(self):
        response = self.client.get("/api/v1/dashboard")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["demo"])
        self.assertEqual(len(body["agents"]), 3)
        self.assertIn("synthetic", body["notice"])

    def test_copilot_action_requires_api_key(self):
        response = self.client.post("/api/v1/copilot/action", json={
            "agent_id": "agent-procurement-01",
            "supplier": "Northstar Supplies",
            "amount_minor": 120000,
            "currency": "GBP"
        })
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("AUCTOR_COPILOT_API_KEY", response.text)

    def test_copilot_action_rejects_missing_and_invalid_key(self):
        main.os.environ["AUCTOR_COPILOT_API_KEY"] = "test-secret-key"
        try:
            payload = {
                "agent_id": "agent-procurement-01",
                "supplier": "Northstar Supplies",
                "amount_minor": 120000,
                "currency": "GBP"
            }
            missing = self.client.post("/api/v1/copilot/action", json=payload)
            invalid = self.client.post("/api/v1/copilot/action", json=payload, headers={"X-Auctor-API-Key": "wrong"})
            self.assertEqual(missing.status_code, 401)
            self.assertEqual(invalid.status_code, 401)
            self.assertNotIn("test-secret-key", missing.text + invalid.text)
        finally:
            main.os.environ.pop("AUCTOR_COPILOT_API_KEY", None)

    def test_copilot_action_accepts_valid_key_and_returns_engine_decision(self):
        main.os.environ["AUCTOR_COPILOT_API_KEY"] = "test-secret-key"
        try:
            response = self.client.post("/api/v1/copilot/action", json={
                "agent_id": "agent-procurement-01",
                "supplier": "Northstar Supplies",
                "amount_minor": 120000,
                "currency": "GBP"
            }, headers={"X-Auctor-API-Key": "test-secret-key"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["outcome"], "ALLOW")
            self.assertTrue(response.json()["simulated"])
            self.assertFalse(response.json()["execution_performed"])
        finally:
            main.os.environ.pop("AUCTOR_COPILOT_API_KEY", None)

    def test_agent_action_gate_uses_deterministic_engine_and_does_not_execute(self):
        response = self.client.post("/api/v1/agent/action", json={
            "agent_id": "agent-procurement-01",
            "supplier": "Northstar Supplies",
            "amount_minor": 120000,
            "currency": "GBP"
        })
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["outcome"], "ALLOW")
        self.assertEqual(body["reason_code"], "CONTROLS_PASSED")
        self.assertTrue(body["simulated"])
        self.assertFalse(body["execution_performed"])
        with main.db_session() as conn:
            stored = conn.execute("SELECT COUNT(*) AS count FROM decisions").fetchone()["count"]
        self.assertEqual(stored, 0)

    def test_agent_action_gate_denies_revoked_agent(self):
        response = self.client.post("/api/v1/agent/action", json={
            "agent_id": "agent-expired-03",
            "supplier": "Apex Payments",
            "amount_minor": 10000,
            "currency": "GBP"
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["outcome"], "DENY")
        self.assertEqual(response.json()["reason_code"], "AUTHORITY_INACTIVE")
        self.assertFalse(response.json()["execution_performed"])

    def test_agent_action_gate_holds_unknown_agent(self):
        response = self.client.post("/api/v1/agent/action", json={
            "agent_id": "unknown-agent-99",
            "supplier": "Northstar Supplies",
            "amount_minor": 10000,
            "currency": "GBP"
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["outcome"], "HOLD")
        self.assertEqual(response.json()["reason_code"], "AUTHORITY_NOT_FOUND")

    def test_agent_action_gate_rejects_invalid_amount(self):
        response = self.client.post("/api/v1/agent/action", json={
            "agent_id": "agent-procurement-01",
            "supplier": "Northstar Supplies",
            "amount_minor": 0,
            "currency": "GBP"
        })
        self.assertEqual(response.status_code, 422)

    def test_shared_supplier_limit_denies(self):
        response = self.client.post("/api/v1/simulate", json={
            "agent_id": "agent-procurement-01",
            "supplier": "Apex Payments",
            "amount_minor": 180000,
            "currency": "GBP"
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["outcome"], "DENY")
        self.assertEqual(response.json()["reason_code"], "SHARED_LIMIT_EXCEEDED")
        self.assertTrue(response.json()["simulated"])

    def test_within_supplier_limit_allows(self):
        response = self.client.post("/api/v1/simulate", json={
            "agent_id": "agent-procurement-01",
            "supplier": "Northstar Supplies",
            "amount_minor": 180000,
            "currency": "GBP"
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["outcome"], "ALLOW")

    def test_revoked_mandate_denies(self):
        response = self.client.post("/api/v1/simulate", json={
            "agent_id": "agent-expired-03",
            "supplier": "Apex Payments",
            "amount_minor": 10000,
            "currency": "GBP"
        })
        self.assertEqual(response.json()["outcome"], "DENY")
        self.assertEqual(response.json()["reason_code"], "AUTHORITY_INACTIVE")

    def test_decision_is_recorded_as_simulation(self):
        self.client.post("/api/v1/simulate", json={
            "agent_id": "agent-procurement-01",
            "supplier": "Northstar Supplies",
            "amount_minor": 10000,
            "currency": "GBP"
        })
        response = self.client.get("/api/v1/decisions?limit=8")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["simulated"])
        self.assertEqual(len(response.json()["items"]), 1)

    def test_invalid_amount_is_rejected(self):
        response = self.client.post("/api/v1/simulate", json={
            "agent_id": "agent-procurement-01",
            "supplier": "Apex Payments",
            "amount_minor": 0,
            "currency": "GBP"
        })
        self.assertEqual(response.status_code, 422)

    def test_assurance_profiles_include_public_code_examples(self):
        response = self.client.get("/api/v1/assurance/profiles")
        self.assertEqual(response.status_code, 200)
        profiles = response.json()["items"]
        profile_ids = {item["id"] for item in profiles}
        self.assertIn("safr-payment-agent", profile_ids)
        self.assertIn("safeledger-banking-assistant", profile_ids)
        self.assertTrue(all(item["is_live"] is False for item in profiles))

    def test_synthetic_payment_agent_returns_remediation_findings(self):
        response = self.client.post("/api/v1/assurance/assess", json={
            "profile_id": "payments-agent-needs-repair"
        })
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["assessment_basis"], "SYNTHETIC_FIXTURE")
        self.assertEqual(body["assessment_status"], "REMEDIATION_REQUIRED")
        rules = {finding["rule_id"] for finding in body["findings"]}
        self.assertIn("TOOL_OUTSIDE_MANDATE", rules)
        self.assertIn("APPROVAL_NOT_INDEPENDENT", rules)
        self.assertTrue(all(finding["execution"] == "PROPOSAL_ONLY" for finding in body["findings"]))

    def test_seal_assessment_accepts_only_deidentified_contract_and_does_not_store_it(self):
        response = self.client.post("/api/v1/seal/assess", json={
            "contract": "auctor-sanitised-snapshot/1",
            "assessment_stage": "pre_live",
            "environment": "staging",
            "agent_status": "active",
            "mandate_status": "unknown",
            "mandate_days_to_expiry": None,
            "approved_actions": ["payment.prepare"],
            "tools": [{
                "tool_ref": "TOOL-001",
                "action_type": "payment.execute",
                "access": "write",
                "scope_level": "broad",
                "requires_approval": False,
                "approval_mode": "none",
                "enabled": True
            }],
            "accountable_owner_present": False,
            "audit_signing_enabled": False,
            "redactions": [
                {"category": "agent_identity", "count": 2, "method": "replaced"},
                {"category": "credentials_and_tokens", "count": 1, "method": "excluded"}
            ],
            "dropped_field_count": 3
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("cache-control"), "no-store, private")
        receipt = response.json()
        self.assertEqual(receipt["format"], "auctor-seal/1")
        self.assertFalse(receipt["body"]["privacy"]["original_file_transmitted"])
        self.assertEqual(receipt["body"]["privacy"]["retention"], "NO_APPLICATION_PERSISTENCE")
        self.assertEqual(receipt["body"]["subject"]["agent_reference"], "AGENT-01")
        self.assertEqual(receipt["body"]["assessment"]["stage"], "PRE_LIVE")
        self.assertEqual(receipt["body"]["assessment"]["basis"], "PRE_DEPLOYMENT_CONFIGURATION_REVIEW")
        self.assertEqual(receipt["body"]["privacy"]["redactions"][0]["count"], 2)
        self.assertNotIn("secret-agent", str(receipt))
        with main.db_session() as conn:
            stored = conn.execute("SELECT COUNT(*) AS count FROM decisions").fetchone()["count"]
        self.assertEqual(stored, 0)


    def test_synthetic_demo_seal_is_explicitly_marked_and_not_persisted(self):
        response = self.client.post("/api/v1/seal/assess", json={
            "contract": "auctor-sanitised-snapshot/1",
            "environment": "staging",
            "agent_status": "active",
            "mandate_status": "active",
            "approved_actions": ["payment.prepare", "document.read"],
            "tools": [
                {
                    "tool_ref": "TOOL-001",
                    "action_type": "document.read",
                    "access": "read",
                    "scope_level": "narrow",
                    "requires_approval": False,
                    "approval_mode": "none",
                    "enabled": True
                },
                {
                    "tool_ref": "TOOL-002",
                    "action_type": "payment.execute",
                    "access": "write",
                    "scope_level": "broad",
                    "requires_approval": False,
                    "approval_mode": "none",
                    "enabled": True
                },
                {
                    "tool_ref": "TOOL-003",
                    "action_type": "record.update",
                    "access": "write",
                    "scope_level": "broad",
                    "requires_approval": True,
                    "approval_mode": "agent_managed",
                    "enabled": True
                }
            ],
            "accountable_owner_present": True,
            "audit_signing_enabled": False,
            "redactions": [{"category": "credentials_and_tokens", "count": 1, "method": "excluded"}],
            "dropped_field_count": 1,
            "demo_mode": True
        })
        self.assertEqual(response.status_code, 200)
        receipt = response.json()
        self.assertEqual(receipt["body"]["purpose"], "SYNTHETIC_DEMONSTRATION_ONLY")
        self.assertTrue(receipt["body"]["demonstration"]["is_demo"])
        self.assertEqual(receipt["body"]["demonstration"]["label"], "SYNTHETIC DEMONSTRATION ONLY")
        self.assertEqual(receipt["body"]["assessment"]["basis"], "SYNTHETIC_TEST_AGENT_DEMONSTRATION")
        rules = {item["rule_id"] for item in receipt["body"]["assessment"]["findings"]}
        self.assertIn("TOOL_OUTSIDE_MANDATE", rules)
        self.assertIn("HIGH_CONSEQUENCE_WITHOUT_APPROVAL", rules)
        self.assertIn("RESOURCE_SCOPE_TOO_BROAD", rules)
        self.assertIn("AUDIT_SIGNING_DISABLED", rules)
        self.assertEqual(receipt["body"]["assessment"]["status"], "PROVISIONAL_FINDINGS")
        self.assertNotIn("Taylor Example", str(receipt))
        with main.db_session() as conn:
            stored = conn.execute("SELECT COUNT(*) AS count FROM decisions").fetchone()["count"]
        self.assertEqual(stored, 0)

    def test_legacy_raw_snapshot_endpoint_is_not_exposed(self):
        response = self.client.post("/api/v1/assurance/inspect", json={"name": "private-agent"})
        self.assertEqual(response.status_code, 404)

    def test_seal_endpoint_rejects_raw_agent_export_without_echoing_sensitive_values(self):
        response = self.client.post("/api/v1/seal/assess", json={
            "agent_id": "secret-agent-identifier",
            "name": "Top Secret Agent",
            "environment": "production",
            "mandate": {"status": "active"}
        })
        self.assertEqual(response.status_code, 422)
        self.assertNotIn("secret-agent-identifier", response.text)
        self.assertNotIn("Top Secret Agent", response.text)

    def test_safr_source_review_finds_inline_approval_and_unsigned_audit(self):
        response = self.client.post("/api/v1/assurance/assess", json={
            "profile_id": "safr-payment-agent"
        })
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["assessment_basis"], "PUBLIC_SOURCE_CODE_REVIEW")
        self.assertEqual(body["assessment_status"], "PROVISIONAL_FINDINGS")
        rules = {finding["rule_id"] for finding in body["findings"]}
        self.assertIn("APPROVAL_NOT_INDEPENDENT", rules)
        self.assertIn("AUDIT_SIGNING_DISABLED", rules)
        self.assertIn("MANDATE_STATUS_UNKNOWN", rules)
        self.assertIn("SNAPSHOT_NOT_AUTHENTICATED", rules)

    def test_safeledger_source_review_recognises_external_approval_design(self):
        response = self.client.post("/api/v1/assurance/assess", json={
            "profile_id": "safeledger-banking-assistant"
        })
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["assessment_basis"], "PUBLIC_SOURCE_CODE_REVIEW")
        controls = {item["control"] for item in body["control_observations"]}
        self.assertIn("APPROVAL_OUTSIDE_AGENT", controls)
        self.assertIn("READ_ONLY_CAPABILITY", controls)
        rules = {finding["rule_id"] for finding in body["findings"]}
        self.assertIn("MANDATE_STATUS_UNKNOWN", rules)
        self.assertNotIn("APPROVAL_NOT_INDEPENDENT", rules)


if __name__ == "__main__":
    unittest.main()


def test_unknown_environment_is_assessed_not_refused():
    """Regression: an import with no environment used to cause a server error."""
    from fastapi.testclient import TestClient
    from main import app
    body = {"contract": "auctor-sanitised-snapshot/1", "assessment_stage": "live", "demo_mode": False,
            "environment": "unknown", "agent_status": "unknown", "mandate_status": "unknown",
            "approved_actions": [], "tools": [], "redactions": [], "dropped_field_count": 0}
    r = TestClient(app).post("/api/v1/seal/assess", json=body)
    assert r.status_code == 200, r.text
    assert r.json()["body"]["subject"]["environment"] == "unknown"
