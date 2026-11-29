import unittest
from datetime import datetime, timedelta, timezone

from engine import AgentAuthority, Exposure, ProposedAction, evaluate_action

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)


def authority(**overrides):
    values = dict(
        agent_id="agent-1", principal_id="org-1", status="ACTIVE",
        mandate_status="ACTIVE", mandate_expires_at=NOW + timedelta(days=10),
        max_action_quantity=250_000, max_action_unit="GBP_MINOR",
        allowed_action_types=frozenset({"purchase"}),
        allowed_resource_ids=frozenset({"Apex"}),
    )
    values.update(overrides)
    return AgentAuthority(**values)


def exposure(**overrides):
    values = dict(
        principal_id="org-1", scope_type="supplier", scope_id="Apex",
        unit="GBP_MINOR", consumed_quantity=800_000,
        limit_quantity=1_000_000, observed_at=NOW,
    )
    values.update(overrides)
    return Exposure(**values)


def action(**overrides):
    values = dict(
        principal_id="org-1", agent_id="agent-1", action_type="purchase",
        scope_type="supplier", scope_id="Apex", quantity=100_000,
        unit="GBP_MINOR",
    )
    values.update(overrides)
    return ProposedAction(**values)


class DecisionEngineTests(unittest.TestCase):
    def test_allow_within_agent_and_shared_limits(self):
        result = evaluate_action(action(), authority(), exposure(), now=NOW)
        self.assertEqual(result.outcome, "ALLOW")
        self.assertEqual(result.proposed_quantity, 900_000)

    def test_deny_shared_resource_limit(self):
        result = evaluate_action(action(quantity=250_000), authority(), exposure(), now=NOW)
        self.assertEqual(result.outcome, "DENY")
        self.assertEqual(result.reason_code, "SHARED_LIMIT_EXCEEDED")

    def test_deny_agent_action_limit(self):
        result = evaluate_action(action(quantity=250_001), authority(), exposure(), now=NOW)
        self.assertEqual(result.reason_code, "ACTION_LIMIT_EXCEEDED")

    def test_deny_unapproved_action_type(self):
        result = evaluate_action(action(action_type="delete"), authority(), exposure(), now=NOW)
        self.assertEqual(result.reason_code, "ACTION_NOT_ALLOWED")

    def test_deny_unapproved_resource(self):
        result = evaluate_action(action(scope_id="Other"), authority(), exposure(scope_id="Other"), now=NOW)
        self.assertEqual(result.reason_code, "RESOURCE_NOT_ALLOWED")

    def test_deny_revoked_authority(self):
        result = evaluate_action(action(), authority(mandate_status="REVOKED"), exposure(), now=NOW)
        self.assertEqual(result.reason_code, "AUTHORITY_INACTIVE")

    def test_deny_expired_authority(self):
        result = evaluate_action(action(), authority(mandate_expires_at=NOW-timedelta(seconds=1)), exposure(), now=NOW)
        self.assertEqual(result.reason_code, "MANDATE_EXPIRED")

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

    def test_hold_unit_mismatch(self):
        result = evaluate_action(action(), authority(),
            exposure(unit="EUR_MINOR"), now=NOW)
        self.assertEqual(result.reason_code, "EXPOSURE_UNIT_MISMATCH")

    def test_hold_exposure_scope_mismatch(self):
        result = evaluate_action(action(scope_id="Other"), authority(allowed_resource_ids=None),
            exposure(scope_id="Apex"), now=NOW)
        self.assertEqual(result.reason_code, "EXPOSURE_SCOPE_MISMATCH")

    def test_deny_wrong_principal(self):
        result = evaluate_action(action(principal_id="other-org"), authority(), exposure(), now=NOW)
        self.assertEqual(result.reason_code, "PRINCIPAL_MISMATCH")

    def test_deny_zero_quantity(self):
        result = evaluate_action(action(quantity=0), authority(), exposure(), now=NOW)
        self.assertEqual(result.reason_code, "INVALID_QUANTITY")

    def test_hold_incomplete_action_context(self):
        result = evaluate_action(action(scope_id=" "), authority(), exposure(), now=NOW)
        self.assertEqual(result.reason_code, "ACTION_CONTEXT_INCOMPLETE")

    def test_core_is_not_finance_specific(self):
        non_financial_action = ProposedAction(
            principal_id="org-1", agent_id="agent-1", action_type="archive",
            scope_type="record_set", scope_id="customer-records",
            quantity=12, unit="RECORDS",
        )
        non_financial_authority = AgentAuthority(
            agent_id="agent-1", principal_id="org-1", status="ACTIVE",
            mandate_status="ACTIVE", mandate_expires_at=NOW + timedelta(days=1),
            allowed_action_types=frozenset({"archive"}),
            allowed_resource_ids=frozenset({"customer-records"}),
        )
        non_financial_exposure = Exposure(
            principal_id="org-1", scope_type="record_set",
            scope_id="customer-records", unit="RECORDS",
            consumed_quantity=20, limit_quantity=100, observed_at=NOW,
        )
        result = evaluate_action(
            non_financial_action, non_financial_authority, non_financial_exposure, now=NOW
        )
        self.assertEqual(result.outcome, "ALLOW")
        self.assertEqual(result.proposed_quantity, 32)


if __name__ == "__main__":
    unittest.main()
