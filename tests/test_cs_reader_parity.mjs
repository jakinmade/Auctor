// The browser reader must give exactly the record the original AAR Copilot Studio reader gives.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { assessEntries } from '../web/cs-reader.js';
import { extractAarFacts } from '../web/acr.js';

const base = new URL('./fixtures/copilot-studio/', import.meta.url).pathname;
function entries(dir) {
  const out = [];
  (function walk(d) { for (const n of fs.readdirSync(d)) { const p = path.join(d, n); if (fs.statSync(p).isDirectory()) walk(p); else out.push({ rel: path.relative(dir, p).split(path.sep).join('/'), bytes: new Uint8Array(fs.readFileSync(p)) }); } })(dir);
  return out.reverse(); // order supplied must not matter
}
const sortKeys = v => Array.isArray(v) ? v.map(sortKeys) : v && typeof v === 'object' ? Object.fromEntries(Object.keys(v).sort().map(k => [k, sortKeys(v[k])])) : v;

for (const agent of ['ms-hr-workday', 'ms-orders-mcp']) {
  test(`browser reader matches the original on ${agent}, every time`, () => {
    const expected = JSON.parse(fs.readFileSync(base + agent + '.expected.json', 'utf8'));
    const runs = new Set();
    for (let i = 0; i < 5; i++) { const r = assessEntries(entries(base + agent), agent); delete r.assessed_at; runs.add(JSON.stringify(sortKeys(r))); }
    assert.equal(runs.size, 1, 'same files, same record');
    assert.deepEqual(JSON.parse([...runs][0]), sortKeys(expected));
  });
}

test('a Copilot Studio record from the browser reader imports as control facts', () => {
  const r = assessEntries(entries(base + 'ms-hr-workday'), 'hr');
  const facts = extractAarFacts(r);
  assert.equal(facts.source_type, 'microsoft_copilot_studio_record');
  assert.equal(facts.executable_action_count, r.actions.length);
});

test('unreadable agent files produce no record (fail closed)', () => {
  assert.throws(() => assessEntries([{ rel: 'topics/bad.yaml', bytes: new TextEncoder().encode('a: [unclosed') }], 'x'), /could not be read/);
});
