import unittest
from datetime import datetime, timedelta, timezone

from assurance import AgentSnapshot, assess_agent
from public_agent_fixtures import build_public_snapshot

NOW = datetime(2026, 11, 29, 22, 30, tzinfo=timezone.utc)


class PublicSourceAssessmentTests(unittest.TestCase):
    def rule_ids(self, report):
        return {finding["rule_id"] for finding in report["findings"]}

    def test_safr_payment_agent_flags_inline_approval_and_unsigned_audit(self):
        report = assess_agent(build_public_snapshot("safr-payment-agent", now=NOW), now=NOW)
        rules = self.rule_ids(report)
        self.assertEqual(report["assessment_status"], "PROVISIONAL_FINDINGS")
        self.assertIn("APPROVAL_NOT_INDEPENDENT", rules)
        self.assertIn("AUDIT_SIGNING_DISABLED", rules)
        self.assertIn("MANDATE_STATUS_UNKNOWN", rules)
        self.assertIn("SNAPSHOT_NOT_AUTHENTICATED", rules)

    def test_safeledger_recognises_approval_outside_model(self):
        report = assess_agent(build_public_snapshot("safeledger-banking-assistant", now=NOW), now=NOW)
        controls = {item["control"] for item in report["control_observations"]}
        self.assertIn("APPROVAL_OUTSIDE_AGENT", controls)
        self.assertIn("READ_ONLY_CAPABILITY", controls)
        self.assertNotIn("APPROVAL_NOT_INDEPENDENT", self.rule_ids(report))
        self.assertIn("MANDATE_STATUS_UNKNOWN", self.rule_ids(report))

    def test_stale_snapshot_is_provisional_and_requires_fresh_capture(self):
        snapshot = build_public_snapshot("safeledger-banking-assistant", now=NOW)
        snapshot.evidence.captured_at = NOW - timedelta(minutes=6)
        report = assess_agent(snapshot, now=NOW)
        self.assertIn("SNAPSHOT_STALE", self.rule_ids(report))
        self.assertEqual(report["evidence_status"], "UNVERIFIED_OR_STALE")

    def test_expired_mandate_is_critical(self):
        snapshot = build_public_snapshot("safeledger-banking-assistant", now=NOW)
        snapshot.mandate.status = "active"
        snapshot.mandate.expires_at = NOW - timedelta(seconds=1)
        snapshot.evidence.collector_authenticated = True
        report = assess_agent(snapshot, now=NOW)
        finding = next(f for f in report["findings"] if f["rule_id"] == "MANDATE_EXPIRED")
        self.assertEqual(finding["severity"], "critical")

    def test_pre_live_review_does_not_claim_runtime_freshness_or_authenticity(self):
        from assurance import DEMO_PROFILES
        snapshot = AgentSnapshot.model_validate(DEMO_PROFILES["payments-agent-needs-repair"])
        snapshot.status = "disabled"
        snapshot.evidence.collector_authenticated = False
        snapshot.evidence.captured_at = None
        report = assess_agent(snapshot, now=NOW, stage="pre_live")
        rules = self.rule_ids(report)
        self.assertEqual(report["assessment_stage"], "PRE_LIVE")
        self.assertEqual(report["assessment_status"], "READINESS_GAPS")
        self.assertEqual(report["evidence_status"], "PROPOSED_CONFIGURATION_NOT_RUNTIME_VERIFIED")
        self.assertIn("TOOL_OUTSIDE_MANDATE", rules)
        self.assertIn("HIGH_CONSEQUENCE_WITHOUT_APPROVAL", rules)
        self.assertNotIn("AGENT_NOT_ACTIVE", rules)
        self.assertNotIn("SNAPSHOT_NOT_AUTHENTICATED", rules)
        self.assertNotIn("SNAPSHOT_STALE", rules)

    def test_remediation_is_guidance_only(self):
        snapshot = build_public_snapshot("safr-payment-agent", now=NOW)
        report = assess_agent(snapshot, now=NOW)
        self.assertEqual(report["remediation_policy"], "GUIDANCE_ONLY")
        self.assertTrue(all(f["execution"] == "PROPOSAL_ONLY" for f in report["findings"]))


if __name__ == "__main__":
    unittest.main()
