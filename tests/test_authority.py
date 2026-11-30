import unittest
from datetime import datetime, timedelta, timezone

from pydantic import ValidationError

from authority import (
    AuthorityPassport, ControlDefinition, DecisionProvenance, DelegationLink,
    EvidenceReference, PolicyPack, canonical_fingerprint,
)

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)


def link(**overrides):
    values = dict(
        delegation_id="del-1", delegator_id="org-1", delegate_id="agent-1",
        issuer_id="issuer-1", approver_id="approver-1", reviewer_id="reviewer-1",
        issued_at=NOW, valid_from=NOW, valid_until=NOW + timedelta(days=30),
    )
    values.update(overrides)
    return DelegationLink(**values)


def passport(**overrides):
    values = dict(
        passport_id="pass-1", version=1, status="ACTIVE",
        tenant_id="tenant-1", principal_id="org-1", agent_id="agent-1",
        platform="test-platform", environment="production",
        delegation_chain=(link(),),
        allowed_actions=frozenset({"purchase"}),
        allowed_resources=frozenset({"supplier:Apex"}),
        valid_from=NOW - timedelta(minutes=1), valid_until=NOW + timedelta(days=10),
        issued_at=NOW, change_reason="Initial issue",
    )
    values.update(overrides)
    return AuthorityPassport(**values)


class AuthorityPassportTests(unittest.TestCase):
    def test_valid_passport_is_immutable(self):
        item = passport()
        self.assertEqual(item.state_at(NOW), "ACTIVE")
        with self.assertRaises(ValidationError):
            item.version = 2

    def test_expiry_is_derived_without_mutating_issued_status(self):
        item = passport(valid_until=NOW + timedelta(seconds=1))
        self.assertEqual(item.state_at(NOW + timedelta(seconds=1)), "EXPIRED")
        self.assertEqual(item.status, "ACTIVE")

    def test_future_passport_is_not_yet_valid(self):
        self.assertEqual(passport(valid_from=NOW + timedelta(days=1)).state_at(NOW), "NOT_YET_VALID")

    def test_revoked_passport_does_not_become_active_by_time_check(self):
        self.assertEqual(passport(status="REVOKED").state_at(NOW), "REVOKED")

    def test_naive_passport_timestamp_rejected(self):
        with self.assertRaises(ValidationError):
            passport(valid_from=datetime(2026, 11, 30, 12, 0))

    def test_action_limit_requires_unit_and_pairing(self):
        with self.assertRaises(ValidationError):
            passport(max_action_quantity=100)
        with self.assertRaises(ValidationError):
            passport(max_action_unit="GBP_MINOR")

    def test_self_delegation_rejected(self):
        with self.assertRaises(ValidationError):
            link(delegate_id="org-1")

    def test_issuer_and_approver_must_be_independent(self):
        with self.assertRaises(ValidationError):
            link(approver_id="issuer-1")

    def test_reviewer_must_be_independent(self):
        with self.assertRaises(ValidationError):
            link(reviewer_id="issuer-1")

    def test_root_link_cannot_have_parent(self):
        with self.assertRaises(ValidationError):
            passport(delegation_chain=(link(parent_delegation_id="parent"),))

    def test_final_delegate_must_be_the_agent(self):
        with self.assertRaises(ValidationError):
            passport(delegation_chain=(link(delegate_id="another-agent"),))

    def test_root_delegator_must_be_principal(self):
        with self.assertRaises(ValidationError):
            passport(delegation_chain=(link(delegator_id="other-org"),))

    def test_broken_delegation_chain_rejected(self):
        first = link()
        second = link(
            delegation_id="del-2", delegator_id="wrong-parent", delegate_id="agent-1",
            parent_delegation_id="del-1", issuer_id="issuer-2", approver_id="approver-2",
            reviewer_id="reviewer-2",
        )
        with self.assertRaises(ValidationError):
            passport(delegation_chain=(first, second))

    def test_duplicate_delegation_ids_rejected(self):
        with self.assertRaises(ValidationError):
            passport(delegation_chain=(link(), link()))

    def test_duplicate_evidence_ids_rejected(self):
        ev = EvidenceReference(
            evidence_id="ev-1", evidence_type="mandate", source="register",
            digest_sha256="a" * 64, captured_at=NOW,
        )
        with self.assertRaises(ValidationError):
            passport(evidence=(ev, ev))

    def test_evidence_digest_and_validity_are_checked(self):
        with self.assertRaises(ValidationError):
            EvidenceReference(
                evidence_id="ev-1", evidence_type="mandate", source="register",
                digest_sha256="not-a-digest", captured_at=NOW,
            )
        with self.assertRaises(ValidationError):
            EvidenceReference(
                evidence_id="ev-1", evidence_type="mandate", source="register",
                digest_sha256="a" * 64, captured_at=NOW, valid_until=NOW,
            )

    def test_unknown_fields_are_rejected(self):
        data = passport().model_dump()
        data["unreviewed_permission"] = True
        with self.assertRaises(ValidationError):
            AuthorityPassport.model_validate(data)

    def test_later_passport_version_requires_immediate_predecessor_and_fingerprint(self):
        with self.assertRaises(ValidationError):
            passport(version=2)
        with self.assertRaises(ValidationError):
            passport(version=3, supersedes_passport_id="pass-1",
                     supersedes_passport_version=1, supersedes_fingerprint_sha256="b" * 64)
        valid = passport(version=2, supersedes_passport_id="pass-0",
                         supersedes_passport_version=1, supersedes_fingerprint_sha256="b" * 64)
        self.assertEqual(valid.version, 2)


class PolicyAndProvenanceTests(unittest.TestCase):
    def control(self, **overrides):
        values = dict(
            control_id="MANDATE_VALID", version=1, objective="Mandate is current",
            applicability=("all_agents",), required_evidence=("authority_passport",),
            evaluation_method="Compare current time with passport validity interval",
            outcomes=("PASS", "FAIL", "INDETERMINATE"), decision_effect="HOLD",
        )
        values.update(overrides)
        return ControlDefinition(**values)

    def test_policy_pack_accepts_versioned_control(self):
        policy = PolicyPack(
            policy_id="baseline", version=1, status="ACTIVE",
            effective_from=NOW, controls=(self.control(),),
        )
        self.assertEqual(policy.controls[0].control_id, "MANDATE_VALID")

    def test_duplicate_control_id_rejected_even_if_version_differs(self):
        with self.assertRaises(ValidationError):
            PolicyPack(
                policy_id="baseline", version=1, status="ACTIVE",
                effective_from=NOW,
                controls=(self.control(), self.control(version=2)),
            )

    def test_policy_window_must_be_valid(self):
        with self.assertRaises(ValidationError):
            PolicyPack(
                policy_id="baseline", version=1, status="ACTIVE",
                effective_from=NOW, effective_until=NOW, controls=(self.control(),),
            )

    def test_later_policy_version_requires_prior_fingerprint(self):
        with self.assertRaises(ValidationError):
            PolicyPack(
                policy_id="baseline", version=2, status="ACTIVE",
                effective_from=NOW, controls=(self.control(),),
            )
        with self.assertRaises(ValidationError):
            PolicyPack(
                policy_id="baseline", version=3, status="ACTIVE",
                effective_from=NOW, supersedes_version=1,
                supersedes_fingerprint_sha256="c" * 64, controls=(self.control(),),
            )
        valid = PolicyPack(
            policy_id="baseline", version=2, status="ACTIVE",
            effective_from=NOW, supersedes_version=1,
            supersedes_fingerprint_sha256="c" * 64, controls=(self.control(),),
        )
        self.assertEqual(valid.version, 2)

    def test_control_outcomes_must_be_unique(self):
        with self.assertRaises(ValidationError):
            self.control(outcomes=("PASS", "PASS"))

    def test_decision_provenance_requires_version_references(self):
        record = DecisionProvenance(
            decision_id="dec-1", evaluated_at=NOW, principal_id="org-1", agent_id="agent-1",
            passport_id="pass-1", passport_version=1, passport_fingerprint_sha256="a" * 64,
            policy_id="baseline", policy_version=2, policy_fingerprint_sha256="b" * 64,
            control_pack_version="1.0.0", adapter_version="1.0.0",
            decision_engine_version="0.1.0", receipt_schema_version="auctor-seal/1",
            evidence_digests=("A" * 64,),
        )
        self.assertEqual(record.evidence_digests, ("a" * 64,))

    def test_invalid_provenance_digest_rejected(self):
        with self.assertRaises(ValidationError):
            DecisionProvenance(
                decision_id="dec-1", evaluated_at=NOW, principal_id="org-1", agent_id="agent-1",
                passport_id="pass-1", passport_version=1, passport_fingerprint_sha256="a" * 64,
                policy_id="baseline", policy_version=1, policy_fingerprint_sha256="b" * 64,
                control_pack_version="1", adapter_version="1", decision_engine_version="1",
                receipt_schema_version="1", evidence_digests=("bad",),
            )

    def test_invalid_passport_or_policy_fingerprint_rejected(self):
        with self.assertRaises(ValidationError):
            DecisionProvenance(
                decision_id="dec-1", evaluated_at=NOW, principal_id="org-1", agent_id="agent-1",
                passport_id="pass-1", passport_version=1, passport_fingerprint_sha256="bad",
                policy_id="baseline", policy_version=1, policy_fingerprint_sha256="b" * 64,
                control_pack_version="1", adapter_version="1", decision_engine_version="1",
                receipt_schema_version="1",
            )

    def test_naive_decision_timestamp_rejected(self):
        with self.assertRaises(ValidationError):
            DecisionProvenance(
                decision_id="dec-1", evaluated_at=datetime(2026, 11, 30, 12, 0),
                principal_id="org-1", agent_id="agent-1", passport_id="pass-1",
                passport_version=1, passport_fingerprint_sha256="a" * 64,
                policy_id="baseline", policy_version=1, policy_fingerprint_sha256="b" * 64,
                control_pack_version="1", adapter_version="1", decision_engine_version="1",
                receipt_schema_version="1",
            )

    def test_fingerprint_is_stable_and_set_order_independent(self):
        a = passport(allowed_actions=frozenset({"purchase", "refund"}))
        b = passport(allowed_actions=frozenset({"refund", "purchase"}))
        self.assertEqual(canonical_fingerprint(a), canonical_fingerprint(b))
        self.assertEqual(len(canonical_fingerprint(a)), 64)

    def test_fingerprint_changes_when_version_changes(self):
        revised = passport(version=2, supersedes_passport_id="pass-0",
                           supersedes_passport_version=1, supersedes_fingerprint_sha256="b" * 64)
        self.assertNotEqual(canonical_fingerprint(passport()), canonical_fingerprint(revised))


if __name__ == "__main__":
    unittest.main()
