import test from 'node:test';
import assert from 'node:assert/strict';
import { extractAarFacts } from '../web/acr.js';

const valid = () => ({
  record_type: 'Agent Authority Record', rules_version: 'AAR-rules 0.1.2',
  summary: { subagents: 2, executable_actions: 2, hand_off_actions: 1, routed_connections: 0 },
  actions: [
    { action: 'MakePayment', target: 'flow://private-target', decided_by: 'LLM', condition: null, llm_filled_inputs: ['amount','payee'], user_confirmation: false },
    { action: 'CheckBalance', target: 'apex://private-target', decided_by: 'Fixed logic', condition: null, llm_filled_inputs: [], user_confirmation: true }
  ]
});

test('extracts capability facts without returning raw targets or input names', () => {
  const facts = extractAarFacts(valid());
  assert.equal(facts.source_type, 'salesforce_agent_authority_record');
  assert.equal(facts.inventory_complete, true);
  assert.equal(facts.subagent_count, 2);
  assert.equal(facts.handoff_action_count, 1);
  assert.equal(facts.handoff_route_configured, false);
  assert.equal(facts.actions[0].decided_by, 'llm');
  assert.equal(facts.actions[0].condition_present, false);
  assert.equal(facts.actions[0].llm_input_count, 2);
  assert.equal(facts.actions[0].user_confirmation_required, false);
  assert.equal(facts.actions[0].action_type, 'other');
  assert.equal(facts.actions[0].access, 'unknown');
  assert.equal(JSON.stringify(facts).includes('private-target'), false);
  assert.equal(JSON.stringify(facts).includes('payee'), false);
});

test('rejects malformed and incomplete AAR records instead of claiming completeness', () => {
  assert.equal(extractAarFacts({}), null);
  const broken = valid(); broken.summary.executable_actions = 1;
  assert.equal(extractAarFacts(broken), null);
  const missing = valid(); delete missing.summary.routed_connections;
  assert.equal(extractAarFacts(missing), null);
});

test('rejects oversized action inventories', () => {
  const large = valid(); large.actions = Array(101).fill(large.actions[0]); large.summary.executable_actions = 101;
  assert.throws(() => extractAarFacts(large), /more than 100/);
});
import fs from 'node:fs';
test('reads a Copilot Studio record into control facts only, the same way every time', () => {
  const rec = JSON.parse(fs.readFileSync(new URL('./fixtures/copilot-studio-hr.aar.json', import.meta.url)));
  const runs = new Set(Array.from({ length: 10 }, () => JSON.stringify(extractAarFacts(rec))));
  assert.equal(runs.size, 1);
  const facts = extractAarFacts(rec);
  assert.equal(facts.source_type, 'microsoft_copilot_studio_record');
  assert.equal(facts.executable_action_count, rec.actions.length);
  const text = JSON.stringify(facts);
  for (const a of rec.actions) { assert.ok(!text.includes(a.topic)); if (a.target) assert.ok(!text.includes(a.target)); }
  assert.ok(facts.actions.some(a => a.access === 'write'));
});
