import unittest
from datetime import datetime, timedelta, timezone

from engine import AgentAuthority, Exposure, ProposedAction, evaluate_action

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)

def authority(**overrides):
    values = dict(agent_id="agent-1", principal_id="org-1", status="ACTIVE",
                  mandate_status="ACTIVE", mandate_expires_at=NOW + timedelta(days=10),
                  max_action_minor=250_000, allowed_suppliers=frozenset({"Apex"}))
    values.update(overrides)
    return AgentAuthority(**values)

def exposure(**overrides):
    values = dict(principal_id="org-1", supplier="Apex", currency="GBP",
                  consumed_minor=800_000, limit_minor=1_000_000, observed_at=NOW)
    values.update(overrides)
    return Exposure(**values)

def action(**overrides):
    values = dict(principal_id="org-1", agent_id="agent-1", supplier="Apex",
                  amount_minor=100_000, currency="GBP")
    values.update(overrides)
    return ProposedAction(**values)

class DecisionEngineTests(unittest.TestCase):
    def test_allow_within_agent_and_shared_limits(self):
        result = evaluate_action(action(), authority(), exposure(), now=NOW)
        self.assertEqual(result.outcome, "ALLOW")
        self.assertEqual(result.proposed_exposure_minor, 900_000)

    def test_deny_shared_supplier_limit(self):
        result = evaluate_action(action(amount_minor=250_000), authority(), exposure(), now=NOW)
        self.assertEqual(result.outcome, "DENY")
        self.assertEqual(result.reason_code, "SHARED_LIMIT_EXCEEDED")

    def test_deny_agent_limit(self):
        result = evaluate_action(action(amount_minor=250_001), authority(), exposure(), now=NOW)
        self.assertEqual(result.reason_code, "AGENT_LIMIT_EXCEEDED")

    def test_deny_revoked_authority(self):
        result = evaluate_action(action(), authority(mandate_status="REVOKED"), exposure(), now=NOW)
        self.assertEqual(result.reason_code, "AUTHORITY_INACTIVE")

    def test_deny_expired_authority(self):
        result = evaluate_action(action(), authority(mandate_expires_at=NOW-timedelta(seconds=1)), exposure(), now=NOW)
        self.assertEqual(result.reason_code, "MANDATE_EXPIRED")

    def test_deny_unapproved_supplier(self):
        result = evaluate_action(action(supplier="Unknown"), authority(), exposure(supplier="Unknown"), now=NOW)
        self.assertEqual(result.reason_code, "SUPPLIER_NOT_ALLOWED")

    def test_hold_missing_authority(self):
        result = evaluate_action(action(), None, exposure(), now=NOW)
        self.assertEqual(result.outcome, "HOLD")
        self.assertEqual(result.reason_code, "AUTHORITY_NOT_FOUND")

    def test_hold_missing_exposure(self):
        result = evaluate_action(action(), authority(), None, now=NOW)
        self.assertEqual(result.reason_code, "EXPOSURE_EVIDENCE_MISSING")

    def test_hold_stale_exposure(self):
        result = evaluate_action(action(), authority(),
            exposure(observed_at=NOW-timedelta(minutes=10)), now=NOW)
        self.assertEqual(result.reason_code, "EXPOSURE_STALE")

    def test_hold_currency_mismatch(self):
        result = evaluate_action(action(currency="GBP"), authority(),
            exposure(currency="EUR"), now=NOW)
        self.assertEqual(result.reason_code, "CURRENCY_MISMATCH")

    def test_deny_wrong_principal(self):
        result = evaluate_action(action(principal_id="other-org"), authority(), exposure(), now=NOW)
        self.assertEqual(result.reason_code, "PRINCIPAL_MISMATCH")

    def test_deny_zero_amount(self):
        result = evaluate_action(action(amount_minor=0), authority(), exposure(), now=NOW)
        self.assertEqual(result.reason_code, "INVALID_AMOUNT")

if __name__ == "__main__":
    unittest.main()
