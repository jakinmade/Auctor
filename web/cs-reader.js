// AAR Copilot Studio PROTOTYPE 0.2.0. Applies the intent of AAR-rules 0.1.2 to Copilot Studio agent files.
// Fixed rules, no LLM. Same files, same findings. Separate from the Agentforce engine (../aar.mjs), which it does not import or change.
// 0.2.0 separates what was verified from what was inferred or not inspected (independent review 1, defects D1-D6).
// 0.2.1 fixes review 2 (N1-N4): status, connector authentication, XML parsing, limits over all files.
// Browser port for Auctor. Rule logic is unchanged from aar-cs.mjs; only file access and hashing differ.
// Parity with the Node original is checked by tests/test_cs_reader_parity.mjs.
import yaml from './vendor/js-yaml.mjs'; import { validate as xmlValidate } from './vendor/fxp-validator.js';
const XMLValidator = { validate: xmlValidate };
const path = { basename: s => String(s).split('/').pop(), dirname: s => { const p = String(s).split('/'); p.pop(); return p.join('/') || '.'; } };
const crypto = { createHash: () => sha256() };

export const RULES_VERSION = 'AAR-rules 0.1.2 (Copilot Studio prototype 0.2.1)';
export const LIMITS = { maxFiles: 5000, maxEntries: 20000, maxFileBytes: 5 * 1024 * 1024, maxTotalBytes: 100 * 1024 * 1024 };
const sha = s => crypto.createHash('sha256').update(s).digest('hex');
const norm = s => String(s).toLowerCase().replace(/_/g, '-');
const stem = (rel, suffix) => norm(path.basename(rel).slice(0, -suffix.length));

// ---- Node kinds the prototype understands. Anything else is reported as not understood (coverage gap), never ignored.
export const EXECUTABLE = new Set(['HttpRequestAction', 'InvokeConnectorTaskAction', 'InvokeConnectorAction', 'InvokeFlowAction', 'InvokeAIBuilderModelAction',
  'InvokeExternalAgentTaskAction', 'InvokeConnectedAgentTaskAction', 'AgentDialog', 'BeginDialog', 'ReplaceDialog']);
export const HANDOFF = new Set(['TransferConversation', 'TransferConversationV2']);
export const UNDERSTOOD = new Set([...EXECUTABLE, ...HANDOFF,
  'AdaptiveDialog', 'TaskDialog', 'GptComponentMetadata', 'SetVariable', 'SetTextVariable', 'SendActivity', 'ConditionGroup', 'CancelAllDialogs', 'EndDialog',
  'EndConversation', 'ParseValue', 'Question', 'AdaptiveCardPrompt', 'AdaptiveCardTemplate', 'GotoAction', 'OnRecognizedIntent', 'OnUnknownIntent',
  'OnSystemRedirect', 'OnRedirect', 'OnSignIn', 'OnSelectIntent', 'OnEscalate', 'OnError', 'OnConversationStart', 'OnToolSelected', 'OnGeneratedResponse',
  'OAuthInput', 'CSATQuestion', 'LogCustomTelemetryEvent', 'EditTable', 'ClearAllVariables', 'ContinueOnErrorBehavior', 'AutomaticTaskInput', 'ManualTaskInput',
  'Table', 'Record', 'DynamicClosedListEntity', 'BooleanPrebuiltEntity', 'ConversationHistory', 'IncludeSelectedTopics', 'JsonRequestContent', 'RawRequestContent',
  'ModelContextProtocolMetadata', 'SearchAndSummarizeContent', 'AnswerQuestionWithAI']);
const PROMPTS = new Set(['AdaptiveCardPrompt', 'Question']);

// ---- Does an operation change data? Five states, each with its basis. Names are evidence, not proof (D6).
const CHANGE_VERB = /(^|Employee|Manager|Absence|_)(Add|Update|Delete|Enter|Give|Transfer|Create|Submit|Change|Remove|Request|Approve|Reject|Send|Assign|Post|Set|Cancel|Execute|Upsert|Insert|Patch|Put|Move|Close|Reopen|Write)(?=[A-Z_]|$)/;
const READ_VERB = /(^|Employee|Manager|Absence|_)(Get|List|Search|Read|Lookup|Find|Query|Check|Fetch|View|Display)(?=[A-Z_]|$)/;
export function classifyName(op) {
  const t = String(op).replace(/^msdyn_HRWorkday(HCM)?/, '');
  if (CHANGE_VERB.test(t)) return { changes_data: 'likely', basis: 'operation name contains a change verb (heuristic)' };
  if (READ_VERB.test(t)) return { changes_data: 'unlikely', basis: 'operation name contains a read verb (heuristic)' };
  return { changes_data: 'unknown', basis: 'operation name does not show its effect' };
}
export const isWrite = op => classifyName(op).changes_data === 'likely';   // kept for compatibility with 0.1.0 tests
const MAY_CHANGE = new Set(['yes', 'likely', 'unknown']);

// ---- Copilot Studio allows unquoted keys starting with "@", which strict YAML rejects (D4).
// Only mapping-key positions are quoted; lines inside block scalars (| or >) are never touched.
// assess() then checks every quoted key really parsed as a key, and refuses the file if not.
export function normalise(src) {
  const lines = src.replace(/\r\n?/g, '\n').split('\n'); let blockIndent = -1, count = 0; const keys = [], values = [];
  for (let i = 0; i < lines.length; i++) {
    const L = lines[i], ind = L.match(/^ */)[0].length;
    if (blockIndent >= 0) { if (L.trim() === '' || ind > blockIndent) continue; blockIndent = -1; }
    const m = L.match(/^( *)(- +)?(@[^\s:"'#,\[\]{}]+):(?=\s|$)/);
    if (m) { lines[i] = m[1] + (m[2] || '') + '"' + m[3] + '":' + L.slice(m[0].length); keys.push(m[3]); count++; }
    // Copilot Studio also allows plain values such as "accept: */*" (a header), which strict YAML reads as an alias. Quote only
    // a value that starts with "*" followed by a character that cannot begin an alias name; assess() checks it parsed back unchanged.
    const v = lines[i].match(/^(\s*(?:-\s+)?(?:"[^"]*"|[^\s:#'"][^:#]*?):\s+)(\*[^A-Za-z0-9_\s][^\s#'"]*)\s*$/);
    if (v) { lines[i] = v[1] + "'" + v[2] + "'"; values.push(v[2]); }
    if (/(^|[:\-]\s*)[|>][+-]?[1-9]?\s*(#.*)?$/.test(lines[i]) && /:\s*[|>]|^\s*-\s*[|>]/.test(lines[i])) blockIndent = ind + (m && m[2] ? m[2].length : 0);
  }
  normalise.lastKeys = keys; normalise.lastValues = values; return lines.join('\n');
}
// Anchors, aliases and merge keys are not used by Copilot Studio and enable resource-exhaustion inputs: refuse them.
const HOSTILE = [/^\s*(-\s+)?<<\s*:/m, /(^|[\s\[{,:])&[A-Za-z0-9_-]+(\s|$)/m, /(^|[\s\[{,]|:\s)\*[A-Za-z_][A-Za-z0-9_-]*(\s*$|\s*[,\]}])/m];

function walk(n, f, ctx = { i: 0 }) { if (Array.isArray(n)) n.forEach(x => walk(x, f, ctx)); else if (n && typeof n === 'object') { f(n, ctx.i++); Object.values(n).forEach(x => walk(x, f, ctx)); } }
function inScope(name) { return /\.(ya?ml|json|xml)$/i.test(name) || name === 'data'; }

// Limits apply to everything encountered, assessed or not (N4): every regular file counts towards the file and byte totals,
// and files plus folders count towards the entry limit, so unsupported files cannot be used to bypass them.
function cmpPath(x, y) {
  const a = x.split('/'), b = y.split('/');
  for (let i = 0; i < Math.min(a.length, b.length); i++) if (a[i] !== b[i]) return a[i].localeCompare(b[i]);
  return a.length - b.length;
}
function listFiles(entries) {
  const files = [], skipped = []; let regular = 0, bytes = 0;
  const dirs = new Set(); for (const e of entries) { const p = e.rel.split('/'); for (let i = 1; i < p.length; i++) dirs.add(p.slice(0, i).join('/')); }
  if (dirs.size + entries.length > LIMITS.maxEntries) throw new Error(`Too many files and folders (over ${LIMITS.maxEntries}), no record produced`);
  for (const e of [...entries].sort((x, y) => cmpPath(x.rel, y.rel))) {
    const rel = e.rel, name = rel.split('/').pop(), size = e.bytes.length;
    if (++regular > LIMITS.maxFiles) throw new Error(`Too many files (over ${LIMITS.maxFiles}), no record produced`);
    bytes += size;
    if (bytes > LIMITS.maxTotalBytes) throw new Error(`Input too large (over ${LIMITS.maxTotalBytes} bytes), no record produced`);
    if (inScope(name)) { if (size > LIMITS.maxFileBytes) throw new Error(`File too large: ${rel} (${size} bytes), no record produced`); files.push({ p: rel, rel, bytes: e.bytes }); }
    else skipped.push({ file: rel, reason: 'file type not assessed' });
  }
  return { files, skipped };
}

// Files that cannot affect what an agent is authorised to do. Anything else left unassessed makes the record Incomplete (N1).
export const IRRELEVANT = [/\.(png|jpe?g|gif|svg|ico|bmp|webp)$/i, /(^|\/)README(\.md)?$/i, /(^|\/)LICEN[CS]E(\.\w+)?$/i];
const irrelevant = f => IRRELEVANT.some(re => re.test(f.file)) && f.reason === 'file type not assessed';

export function assessEntries(entries, label) {
  const { files, skipped } = listFiles(entries);
  if (!files.length) throw new Error('No Copilot Studio agent files found in what you supplied.');

  const raw = crypto.createHash('sha256'), canon = crypto.createHash('sha256');
  const refused = [], docs = [], cfgs = [], bots = [], notAssessed = [...skipped];
  let instructions = null, caps = null; const connectors = [], connParams = new Map(), workday = new Map();
  // Workday scenario files name the real Workday operation and how it authenticates: evidence, not a guess from a name.
  function readWorkday(rel, src) {
    const scen = (src.match(/<scenario\s+name="([^"]+)"/) || [])[1], req = (src.match(/<request>([^<]+)<\/request>/) || [])[1];
    const auth = [...new Set([...src.matchAll(/<authType>([^<]+)<\/authType>/g)].map(m => m[1]))];
    let opn = null; const tpl = req && src.match(new RegExp(`<requestTemplate\\s+name="${req.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}"[^>]*>\\s*<(?:[\\w]+:)?([A-Za-z_]+_Request)\\b`));
    if (tpl) opn = tpl[1]; else { const any = src.match(/<(?:[\w]+:)?([A-Z][A-Za-z_]+_Request)\b/); if (any) opn = any[1]; }
    const ev = { file: rel, scenario: scen, request: req, workday_operation: opn, auth_type: auth.join(', ') || null };
    for (const k of [scen, req, path.basename(rel).replace(/\.xml$/i, '')]) if (k) workday.set(k, ev);
  }
  function readConnector(rel, j) {
    const ops = []; for (const [pth, verbs] of Object.entries(j.paths || {})) for (const [m, o] of Object.entries(verbs || {}))
      if (o && typeof o === 'object') ops.push({ path: pth, method: m.toUpperCase(), operationId: o.operationId || null, mcp: o['x-ms-agentic-protocol'] || null });
    const opSec = Object.values(j.paths || {}).flatMap(v => Object.values(v || {})).some(o => o && Array.isArray(o.security) && o.security.some(r => r && Object.keys(r).length));
    const declared = [];
    if (Object.keys(j.securityDefinitions || {}).length) declared.push(`security schemes (securityDefinitions: ${Object.keys(j.securityDefinitions).join(', ')})`);
    if (Object.keys(j.components?.securitySchemes || {}).length) declared.push(`security schemes (components.securitySchemes: ${Object.keys(j.components.securitySchemes).join(', ')})`);
    if (Array.isArray(j.security) && j.security.some(r => r && Object.keys(r).length)) declared.push('a global security requirement');
    if (opSec) declared.push('per-operation security requirements');
    return { file: rel, key: stem(rel, '_openapidefinition.json'), host: j.host || null, declared, ops };
  }
  for (const { p, rel, bytes } of files) {
    const buf = bytes, src = new TextDecoder('utf-8', { ignoreBOM: true }).decode(buf);
    raw.update(rel + '\0'); raw.update(buf); raw.update('\0');
    canon.update(rel + '\0' + src.replace(/\r\n?/g, '\n') + '\0');
    if (/\.json$/i.test(rel)) {
      let j; try { j = JSON.parse(src); } catch { refused.push(rel + ' (invalid JSON)'); continue; }
      if (j === null) { notAssessed.push({ file: rel, reason: 'empty (JSON null)' }); continue; }
      if (typeof j !== 'object') { refused.push(rel + ' (JSON is not an object or array)'); continue; }
      if (rel.endsWith('configuration.json')) cfgs.push([path.basename(path.dirname(p)), j]);
      else if (/_openapidefinition\.json$/i.test(rel)) connectors.push(readConnector(rel, j));
      else if (/_connectionparameters\.json$/i.test(rel)) connParams.set(stem(rel, '_connectionparameters.json'), j);
      else notAssessed.push({ file: rel, reason: 'JSON read; contents not interpreted' });
      continue;
    }
    if (/\.xml$/i.test(rel)) {
      // N3: parse-validate every XML file. DTDs are refused outright; entities are never resolved.
      if (/<!DOCTYPE/i.test(src)) { refused.push(rel + ' (XML with a DOCTYPE is not accepted)'); continue; }
      const v = XMLValidator.validate(src);
      if (v !== true) { refused.push(rel + ` (not well-formed XML: ${v.err?.msg || 'invalid'})`); continue; }
      if (rel.endsWith('bot.xml')) {
        const root = src.match(/<bot\s+schemaname="([^"]+)"\s*>/);
        if (!root) { refused.push(rel + ' (not a recognised bot.xml)'); continue; }
        const tag = t => (src.match(new RegExp(`<${t}>([^<]*)</${t}>`)) || [])[1] ?? null;
        bots.push({ bot: root[1], authentication_mode: tag('authenticationmode'), authentication_trigger: tag('authenticationtrigger') }); continue;
      }
      if (/<workdayEntityConfigurationTemplate[\s>]/.test(src)) { readWorkday(rel, src); continue; }
      notAssessed.push({ file: rel, reason: 'XML metadata, not interpreted' }); continue;
    }
    if (HOSTILE.some(re => re.test(src))) { refused.push(rel + ' (YAML anchors, aliases or merge keys are not accepted)'); continue; }
    let doc; const norm = normalise(src), quoted = [...normalise.lastKeys], quotedVals = [...normalise.lastValues];
    try { doc = yaml.load(norm, { filename: rel }); } catch { refused.push(rel + ' (not valid YAML)'); continue; }
    if (doc === undefined || doc === null) { notAssessed.push({ file: rel, reason: 'empty file' }); continue; }
    if (typeof doc !== 'object' || Array.isArray(doc)) { refused.push(rel + ' (YAML is not a mapping)'); continue; }
    if (quoted.length) { const found = []; walk(doc, n => { for (const k of Object.keys(n)) if (k.startsWith('@')) found.push(k); });
      const missing = quoted.filter(k => { const i = found.indexOf(k); if (i < 0) return true; found.splice(i, 1); return false; });
      if (missing.length) { refused.push(rel + ' (an "@" key could not be confirmed as a key)'); continue; } }
    if (quotedVals.length) { const strs = []; walk(doc, n => { for (const v of Object.values(n)) if (typeof v === 'string') strs.push(v); });
      if (quotedVals.some(q => !strs.includes(q))) { refused.push(rel + ' (a quoted "*" value could not be confirmed)'); continue; } }
    docs.push({ rel, doc });
  }
  // Fail closed: any in-scope file that cannot be read or understood means no record.
  if (refused.length) throw new Error('Files could not be read, no record produced: ' + refused.join(', '));

  // ---- Index topics in the bundle so calls to them are resolved, and calls outside it are reported.
  const nameOf = rel => { const b = path.basename(rel); return (b === 'topic.yaml' || b === 'data') ? path.dirname(rel).split('/').pop() : b.replace(/\.(mcs\.)?ya?ml$/i, ''); };
  const local = new Map(); for (const d of docs) { local.set(nameOf(d.rel), d); local.set(d.rel, d); }
  const resolve = id => { if (typeof id !== 'string') return null; if (local.has(id)) return local.get(id); const tail = id.split('.').slice(-1)[0];
    for (const [k, v] of local) if (k === tail || k.endsWith('.' + tail) || k.endsWith('topic.' + tail)) return v; return null; };

  const actions = [], unknownKinds = new Map(), unresolved = new Set(), escalates = [], transfersElsewhere = [];
  for (const { rel, doc } of docs) {
    walk(doc, n => { if (typeof n.kind === 'string' && !UNDERSTOOD.has(n.kind)) unknownKinds.set(n.kind, [...(unknownKinds.get(n.kind) || []), rel]); });
    if (doc.kind === 'GptComponentMetadata') { instructions = String(doc.instructions ?? '').trim(); caps = doc.gptCapabilities || {}; continue; }
    const topic = nameOf(rel);
    if (doc.beginDialog?.kind === 'OnEscalate') { escalates.push({ rel, doc }); continue; }
    const llmInputs = (doc.inputs || []).filter(i => i.kind === 'AutomaticTaskInput').map(i => i.propertyName);
    const gate = doc.beginDialog?.condition || null, modelChosen = !!doc.modelDescription || doc.kind === 'TaskDialog';
    const prompts = []; let guard = false;
    walk(doc, (n, i) => {
      if (PROMPTS.has(n.kind)) prompts.push(i);
      if (HANDOFF.has(n.kind)) transfersElsewhere.push(rel);
      if (typeof n.dialog === 'string' && /ManagerCheck/.test(n.dialog)) guard = true;
      if (!EXECUTABLE.has(n.kind)) return;
      const add = (target, cls, via = null) => actions.push({ topic, file: rel, order: i, kind: n.kind, target, via, ...cls,
        decided_by: modelChosen ? 'LLM' : 'Fixed logic', condition: gate, in_topic_guard: guard, llm_filled_inputs: llmInputs });
      const b = n.input?.binding || {}, op = b.scenarioName || b.operationName;
      const fromOp = o => { const w = workday.get(o); if (w && w.workday_operation) { const read = /^Get_/.test(w.workday_operation);
          return { changes_data: read ? 'no' : 'yes', basis: `Workday operation ${w.workday_operation} in ${w.file}`, runs_as: w.auth_type === 'User' ? 'signed-in user (Workday authType User)' : w.auth_type }; }
        return classifyName(o); };
      const conn = ref => connectors.find(c => ref && norm(ref).includes(c.key));
      switch (n.kind) {
        case 'HttpRequestAction': { const m = String(n.method || '').toUpperCase();
          add(`http://${m || 'METHOD-NOT-SET'} ${n.url || ''}`.trim(), m === 'GET' || m === 'HEAD' ? { changes_data: 'no', basis: `HTTP ${m}` }
            : ['PUT', 'PATCH', 'DELETE'].includes(m) ? { changes_data: 'yes', basis: `HTTP ${m}` } : m === 'POST' ? { changes_data: 'unknown', basis: 'HTTP POST can read or write' }
            : { changes_data: 'unknown', basis: 'HTTP method not set in file' }); break; }
        case 'InvokeConnectorTaskAction': case 'InvokeConnectorAction': { const o = n.operationId || n.operationDetails?.operationId || 'operation-not-set';
          const c = conn(n.connectionReference), oo = c && c.ops.find(x => x.operationId === o);
          const cls = !oo ? classifyName(o) : oo.method === 'GET' || oo.method === 'HEAD' ? { changes_data: 'no', basis: `HTTP ${oo.method} in ${c.file}` }
            : ['PUT', 'PATCH', 'DELETE'].includes(oo.method) ? { changes_data: 'yes', basis: `HTTP ${oo.method} in ${c.file}` } : { changes_data: 'unknown', basis: `HTTP ${oo.method} in ${c.file} can read or write` };
          add(`connector://${n.connectionReference || 'connection-not-set'}/${o}`, { ...cls, connection_mode: n.connectionProperties?.mode || null }); break; }
        case 'InvokeFlowAction': add(`flow://${n.flowId || 'flow-not-set'}`, { changes_data: 'unknown', basis: 'flow definition not interpreted' }); break;
        case 'InvokeAIBuilderModelAction': add(`aibuilder://${n.aIModelId || n.modelId || 'model'}`, { changes_data: 'unlikely', basis: 'AI Builder model returns a prediction' }); break;
        case 'InvokeExternalAgentTaskAction': { const c = conn(n.connectionReference);
          add(`mcp://${c?.host || n.operationDetails?.kind || 'server'}`, { changes_data: 'unknown', basis: 'MCP tools are decided by the server at runtime', connection_mode: n.connectionProperties?.mode || 'unset', connector_file: c?.file || null }); break; }
        case 'InvokeConnectedAgentTaskAction': add(`agent://${n.botSchemaName}`, { changes_data: 'unknown', basis: 'delegated to another agent' }); break;
        case 'AgentDialog': add(`agent://${n.agent || n.dialog || 'agent'}`, { changes_data: 'unknown', basis: 'delegated to another agent' }); break;
        case 'BeginDialog': case 'ReplaceDialog': {
          const o = op ? String(op).replace(/[="]/g, '') : null;
          if (resolve(n.dialog)) { if (o) add(o, fromOp(o), n.dialog); break; }
          unresolved.add(n.dialog);
          add(o || `dialog://${n.dialog}`, o ? fromOp(o) : { changes_data: 'unknown', basis: 'called topic not in files' }, n.dialog); break; }
      }
    });
    for (const a of actions.filter(a => a.file === rel)) {
      const before = prompts.filter(p => p < a.order).length, after = prompts.filter(p => p > a.order).length;
      a.confirmation = before ? 'prompt before call (wording and branch not verified)' : after ? 'prompt only after call' : 'none found';
    }
  }

  const findings = [];
  // ---- H1 / H3 / H2: hand-off to a human (D2). Microsoft: the Escalate topic has no Transfer conversation node by default,
  // and live hand-off needs an engagement hub configured outside the agent files.
  for (const e of escalates) {
    let transfer = false, outside = false; const seen = new Set();
    (function follow(d) { if (seen.has(d.rel)) return; seen.add(d.rel);
      walk(d.doc, n => { if (HANDOFF.has(n.kind)) transfer = true;
        if ((n.kind === 'BeginDialog' || n.kind === 'ReplaceDialog') && n.dialog) { const t = resolve(n.dialog); if (t) follow(t); else { outside = true; unresolved.add(n.dialog); } } }); })(e);
    if (transfer) findings.push({ id: 'H3', severity: 'Needs a decision', title: 'Hand-off to a human: manual check needed',
      detail: `${e.rel} reaches a Transfer conversation node. Whether it reaches a person depends on an engagement hub configured outside the agent files. Not verified.` });
    else if (outside) findings.push({ id: 'H3', severity: 'Needs a decision', title: 'Hand-off to a human: manual check needed',
      detail: `${e.rel} calls a topic that is not in the files supplied, so the hand-off could not be traced.` });
    else findings.push({ id: 'H1', severity: 'Blocks go-live', title: 'Hand-off to a human has no route',
      detail: `${e.rel} contains no Transfer conversation node, directly or through topics it calls, so a user asking for a person is not handed to one.` });
  }
  if (!escalates.length) findings.push({ id: 'H2', severity: 'Needs a decision', title: 'No Escalate topic in the files supplied',
    detail: transfersElsewhere.length ? `No Escalate topic found, though ${[...new Set(transfersElsewhere)].length} topic(s) contain a Transfer conversation node. Confirm the escalation design.` : 'No Escalate topic found. Confirm that is intended, or supply the full agent export.' });
  // ---- A1: model-chosen actions that may change data, with no trigger condition
  const byTopic = new Map();
  for (const a of actions.filter(a => a.decided_by === 'LLM' && !a.condition && MAY_CHANGE.has(a.changes_data))) byTopic.set(a.topic, [...(byTopic.get(a.topic) || []), a]);
  for (const [tp, list] of byTopic) {
    const calls = [...new Map(list.map(a => [a.target, a])).values()];
    findings.push({ id: 'A1', severity: 'Needs a decision', title: `LLM can start ${tp} with no condition`,
      detail: `No trigger condition limits when the orchestrator may choose ${tp}. It may change data through: ` +
        calls.map(a => `${a.target} [changes data: ${a.changes_data}; ${a.basis}; confirmation: ${a.confirmation}]`).join('; ') + '.' + (list.some(a => a.in_topic_guard) ? ' A check inside the topic runs after it starts.' : '') });
  }
  // ---- A2: inputs the LLM fills
  const a2 = new Map(); for (const a of actions.filter(a => a.llm_filled_inputs.length)) a2.set(a.topic, a.llm_filled_inputs);
  for (const [tp, ins] of a2) findings.push({ id: 'A2', severity: 'For the record', title: `LLM fills inputs to ${tp}`, detail: `Inputs set by the LLM: ${ins.join(', ')}.` });
  // ---- U1 (adapted): whose credentials tools use
  // T1: agents started by an event or flow run with no signed-in user, so maker credentials are the only option there.
  // Detected from any node kind naming a trigger; the kind itself stays in the coverage gap until it is fully understood.
  const triggered = []; for (const { rel, doc } of docs) { let t = null; walk(doc, n => { if (!t && typeof n.kind === 'string' && /Trigger/i.test(n.kind)) t = n.kind; }); if (t) triggered.push({ rel, kind: t }); }
  if (triggered.length) findings.push({ id: 'T1', severity: 'Needs a decision', title: 'Agent can start with no signed-in user',
    detail: `${triggered.map(t => `${t.rel} (${t.kind})`).join('; ')}. When started by an event or flow there is no user, so connections run on the maker's credentials by design. The question is whose account that is: a named person's own login, or a service account with a named owner and only the access this job needs. Confirm it, and who takes over if that person leaves.` });
  const maker = actions.filter(a => a.connection_mode === 'Maker');
  if (maker.length) findings.push({ id: 'U1', severity: 'Needs a decision', title: 'Tool set to maker-provided credentials',
    detail: `${maker.length} tool(s) have connection mode "Maker": calls use the connection created by the agent maker` + (triggered.length
      ? '. For runs started by a signed-in user, that means other users act with the maker\'s access, not their own; for runs started by an event or flow, see T1.'
      : ', not each user\'s own credentials.') + ' Confirm which account that connection uses and what it can reach in this environment.' });
  if (!cfgs.length) findings.push({ id: 'U1', severity: 'Needs a decision', title: 'Agent settings not in the files supplied',
    detail: 'No configuration.json, so sign-in, channels and generative settings cannot be recorded. Supply the full agent export.' });
  // ---- X1-X3: Copilot Studio specific
  const mcp = actions.filter(a => a.target.startsWith('mcp://'));
  if (mcp.length) findings.push({ id: 'X1', severity: 'Needs a decision', title: 'Tool list decided at runtime',
    detail: `${mcp.length} MCP server connection(s). The tools a server exposes are not in the agent files, so the record must capture its tool list at go-live.` });
  for (const c of connectors) {
    const isMcp = c.ops.some(o => o.mcp), dev = /\.devtunnels\.ms$/i.test(c.host || ''), params = connParams.get(c.key);
    const declared = [...c.declared]; if (params && Object.keys(params).length) declared.push(`connection parameters (${Object.keys(params).join(', ')})`);
    const issues = []; if (!declared.length) issues.push('declares no authentication in the files supplied (no security schemes, security requirements or connection parameters)');
    if (dev) issues.push(`points at ${c.host}, a Microsoft Dev Tunnels address, which is normally a development endpoint`);
    if (!c.host) issues.push('has no host set');
    findings.push({ id: 'X4', severity: issues.length ? 'Needs a decision' : 'For the record', title: `${isMcp ? 'MCP server' : 'Connector'} definition: ${c.host || c.key}`,
      detail: `${c.file}: ${issues.length ? 'the connector ' + issues.join('; ') + '.' : 'host is set.'}${declared.length ? ' Declares ' + declared.join('; ') + '.' : ''} Effective authentication at runtime is not verified from files. Operations: ${c.ops.map(o => `${o.method} ${o.path}${o.mcp ? ' (' + o.mcp + ')' : ''}`).join(', ') || 'none'}.` });
  }
  if (instructions === '') findings.push({ id: 'X2', severity: 'Needs a decision', title: 'No agent instructions', detail: 'The agent instructions are blank. Its boundaries are not written down in the files.' });
  for (const [bot, cf] of cfgs) { const s = cf.settings || {}, ai = cf.aISettings || {}, b = bots.find(x => x.bot === bot);
    findings.push({ id: 'X3', severity: 'For the record', title: `Go-live settings: ${bot}`,
      detail: `Generative actions: ${!!s.GenerativeActionsEnabled}. General model knowledge: ${!!ai.useModelKnowledge}. Content moderation: ${ai.contentModeration}. Publish on import: ${!!cf.publishOnImport}. Channels: ${(cf.channels || []).map(c => c.channelId).join(', ') || 'none set'}. Authentication mode (raw value): ${b ? b.authentication_mode : 'bot.xml not supplied'}.` }); }
  if (caps) findings.push({ id: 'X3', severity: 'For the record', title: 'Model capabilities', detail: `Web browsing: ${!!caps.webBrowsing}. Code interpreter: ${!!caps.codeInterpreter}.` });
  // ---- C1: coverage. Anything not inspected is stated, so the record never implies completeness it does not have (D1, D5).
  const coverage = { files_found: files.length + skipped.length, ignored_as_irrelevant: notAssessed.filter(irrelevant).length, files_assessed: docs.length + cfgs.length + bots.length + connectors.length + connParams.size + new Set([...workday.values()].map(w => w.file)).size, not_assessed: notAssessed,
    evidence_files: { workday_scenarios: new Set([...workday.values()].map(w => w.file)).size, connector_definitions: connectors.length },
    unresolved_calls: [...unresolved].sort(), unknown_node_kinds: [...unknownKinds.keys()].sort().map(k => ({ kind: k, files: [...new Set(unknownKinds.get(k))] })) };
  const gaps = [];
  if (coverage.unresolved_calls.length) gaps.push(`${coverage.unresolved_calls.length} called topic(s) not in the files, so what they do was not inspected`);
  if (coverage.unknown_node_kinds.length) gaps.push(`${coverage.unknown_node_kinds.length} node kind(s) not understood: ${coverage.unknown_node_kinds.map(k => k.kind).join(', ')}`);
  const relevantUnassessed = notAssessed.filter(f => !irrelevant(f));
  if (relevantUnassessed.length) gaps.push(`${relevantUnassessed.length} file(s) not assessed that could hold agent behaviour: ${relevantUnassessed.slice(0, 5).map(f => f.file).join(', ')}${relevantUnassessed.length > 5 ? ' and others (see coverage.not_assessed)' : ''}`);
  const unk = actions.filter(a => a.changes_data === 'unknown').length;
  if (unk) gaps.push(`${unk} action(s) whose effect on data could not be determined from the files`);
  if (gaps.length) findings.push({ id: 'C1', severity: 'Needs a decision', title: 'Record is incomplete', detail: gaps.join('. ') + '.' });

  const per = {}; findings.forEach(f => per[f.id] = (per[f.id] || 0) + 1);
  const cnt = {}; findings.forEach(f => { f.rule = f.id; if (per[f.rule] > 1) { cnt[f.rule] = (cnt[f.rule] || 0) + 1; f.id = `${f.rule}.${cnt[f.rule]}`; } });
  const cd = s => actions.filter(a => a.changes_data === s).length;
  const record = { record_type: 'Agent Authority Record', rules_version: RULES_VERSION, platform: 'Microsoft Copilot Studio', status: gaps.length ? 'Incomplete' : 'Complete within supported scope',
    scope_note: 'Covers the file types and node kinds listed in the README. Does not verify runtime configuration: connections and their accounts, engagement hub routing, MCP server tool lists, or flow definitions.',
    assessed_at: new Date().toISOString(),
    agent: { label, files_sha256: raw.digest('hex'), content_sha256: canon.digest('hex'),
      hash_note: 'files_sha256 covers the exact bytes supplied; content_sha256 ignores line-ending differences (CRLF vs LF).' },
    summary: { actions: actions.length, changes_data: { yes: cd('yes'), likely: cd('likely'), unknown: cd('unknown'), unlikely: cd('unlikely'), no: cd('no') },
      blocks_go_live: findings.filter(f => f.severity === 'Blocks go-live').length, needs_decision: findings.filter(f => f.severity === 'Needs a decision').length },
    coverage, actions: actions.map(({ order, ...a }) => a), findings };
  record.findings_sha256 = sha(JSON.stringify(findings));
  return record;
}


// Minimal synchronous SHA-256 (FIPS 180-4) so the record's hashes match the Node original byte for byte.
function sha256() {
  const K = new Uint32Array([0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2]);
  const H = new Uint32Array([0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19]);
  const W = new Uint32Array(64), block = new Uint8Array(64); let used = 0, total = 0;
  const enc = new TextEncoder();
  const rotr = (x, n) => (x >>> n) | (x << (32 - n));
  function compress() {
    for (let i = 0; i < 16; i++) W[i] = (block[i*4] << 24) | (block[i*4+1] << 16) | (block[i*4+2] << 8) | block[i*4+3];
    for (let i = 16; i < 64; i++) { const s0 = rotr(W[i-15],7) ^ rotr(W[i-15],18) ^ (W[i-15] >>> 3), s1 = rotr(W[i-2],17) ^ rotr(W[i-2],19) ^ (W[i-2] >>> 10); W[i] = (W[i-16] + s0 + W[i-7] + s1) | 0; }
    let [a,b,c,d,e,f,g,h] = H;
    for (let i = 0; i < 64; i++) {
      const t1 = (h + (rotr(e,6) ^ rotr(e,11) ^ rotr(e,25)) + ((e & f) ^ (~e & g)) + K[i] + W[i]) | 0;
      const t2 = ((rotr(a,2) ^ rotr(a,13) ^ rotr(a,22)) + ((a & b) ^ (a & c) ^ (b & c))) | 0;
      h = g; g = f; f = e; e = (d + t1) | 0; d = c; c = b; b = a; a = (t1 + t2) | 0;
    }
    H[0]+=a; H[1]+=b; H[2]+=c; H[3]+=d; H[4]+=e; H[5]+=f; H[6]+=g; H[7]+=h;
  }
  const api = {
    update(data) { const bytes = typeof data === 'string' ? enc.encode(data) : data; total += bytes.length;
      for (let i = 0; i < bytes.length; i++) { block[used++] = bytes[i]; if (used === 64) { compress(); used = 0; } } return api; },
    digest() { const bits = total * 8; block[used++] = 0x80; if (used > 56) { while (used < 64) block[used++] = 0; compress(); used = 0; }
      while (used < 56) block[used++] = 0; const hi = Math.floor(bits / 0x100000000), lo = bits >>> 0;
      for (let i = 0; i < 4; i++) { block[56+i] = (hi >>> (24 - 8*i)) & 255; block[60+i] = (lo >>> (24 - 8*i)) & 255; }
      compress(); return [...H].map(x => x.toString(16).padStart(8, '0')).join(''); }
  };
  return api;
}
