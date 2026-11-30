import unittest
from datetime import datetime, timezone

from assurance import assess_agent
from privacy import SanitisedAgentSnapshot, to_internal_snapshot

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)

def payload(**overrides):
    value = {
        'environment': 'staging', 'agent_status': 'active', 'mandate_status': 'active',
        'approved_actions': ['payment.prepare'],
        'tools': [{'tool_ref': 'TOOL-001', 'action_type': 'payment.execute',
            'access': 'write', 'scope_level': 'narrow', 'requires_approval': False,
            'approval_mode': 'none', 'enabled': True, 'invocation_control': 'llm',
            'availability_condition_present': False, 'llm_input_count': 2,
            'user_confirmation_required': False}],
        'capability_record_version': 'acr/1', 'capability_source_type': 'generic_json_snapshot',
        'capability_inventory_complete': True, 'subagent_count': 2,
        'handoff_action_count': 1, 'handoff_route_configured': False,
        'accountable_owner_present': True, 'audit_signing_enabled': True,
        'redactions': [], 'dropped_field_count': 0
    }
    value.update(overrides)
    return value

class AgentCapabilityRecordTests(unittest.TestCase):
    def test_contract_maps_allowlisted_capability_facts(self):
        snapshot = SanitisedAgentSnapshot.model_validate(payload())
        internal = to_internal_snapshot(snapshot, now=NOW)
        self.assertEqual(internal.tools[0].invocation_control, 'llm')
        self.assertEqual(internal.tools[0].llm_input_count, 2)
        self.assertEqual(internal.subagent_count, 2)

    def test_contract_rejects_unrecognised_raw_fields(self):
        value = payload()
        value['tools'][0]['raw_target_name'] = 'private-connector-name'
        with self.assertRaises(Exception):
            SanitisedAgentSnapshot.model_validate(value)

    def test_unconditioned_llm_action_and_missing_handoff_route_are_flagged(self):
        snapshot = to_internal_snapshot(SanitisedAgentSnapshot.model_validate(payload()), now=NOW)
        snapshot.evidence.source = 'test'
        snapshot.evidence.collector_authenticated = True
        snapshot.evidence.captured_at = NOW
        report = assess_agent(snapshot, now=NOW, stage='pre_live')
        rule_ids = {finding['rule_id'] for finding in report['findings']}
        self.assertIn('LLM_ACTION_UNCONDITIONED', rule_ids)
        self.assertIn('HUMAN_HANDOFF_ROUTE_MISSING', rule_ids)

    def test_incomplete_inventory_does_not_claim_handoff_absence(self):
        snapshot = to_internal_snapshot(SanitisedAgentSnapshot.model_validate(payload(
            capability_inventory_complete=False, handoff_action_count=0,
            handoff_route_configured=None)), now=NOW)
        report = assess_agent(snapshot, now=NOW, stage='pre_live')
        rule_ids = {finding['rule_id'] for finding in report['findings']}
        controls = {item['control'] for item in report['control_observations']}
        self.assertNotIn('HUMAN_HANDOFF_ROUTE_MISSING', rule_ids)
        self.assertNotIn('NO_HUMAN_HANDOFF_IDENTIFIED', controls)

if __name__ == '__main__':
    unittest.main()