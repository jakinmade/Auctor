const boundedCount = value => Number.isInteger(value) && value >= 0 && value <= 100 ? value : null;

/** Recognise an AAR JSON record produced by the compiler-backed AAR CLI.
 * This checks its record shape only; it does not authenticate the file or
 * prove that the source export is the currently deployed agent.
 */
export function extractAarFacts(record) {
  if (!record || typeof record !== 'object' || Array.isArray(record)) return null;
  if (record.record_type !== 'Agent Authority Record') return null;
  if (record.platform === 'Microsoft Copilot Studio') return extractCopilotStudioFacts(record);
  if (typeof record.rules_version !== 'string' || !record.rules_version.startsWith('AAR-rules ')) return null;
  const summary = record.summary;
  if (!summary || typeof summary !== 'object' || Array.isArray(summary) || !Array.isArray(record.actions)) return null;
  if (record.actions.length > 100) throw new Error('This AAR contains more than 100 executable actions. Split the assessment or reduce the export.');
  const subagents = boundedCount(summary.subagents);
  const executableActions = boundedCount(summary.executable_actions);
  const handoffActions = boundedCount(summary.hand_off_actions);
  const routedConnections = boundedCount(summary.routed_connections);
  if ([subagents, executableActions, handoffActions, routedConnections].some(value => value === null)) return null;
  if (executableActions !== record.actions.length) return null;
  const actions = record.actions.map(action => {
    if (!action || typeof action !== 'object' || Array.isArray(action)) throw new Error('The AAR action inventory contains an invalid entry.');
    const inputs = Array.isArray(action.llm_filled_inputs) ? action.llm_filled_inputs.length : 0;
    if (inputs > 100) throw new Error('An AAR action contains too many model-populated inputs.');
    return {
      action: typeof action.action === 'string' ? action.action : '',
      action_type: (() => {
        const target = String(action.target || '').replace(/([a-z])([A-Z])/g, '$1 $2').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
        if (/\b(payment|payout|transfer|refund)\b/.test(target)) return 'payment.execute';
        if (/\b(document|file|record)\b/.test(target) && /\b(read|get|search|list)\b/.test(target)) return 'document.read';
        if (/\b(document|file|record)\b/.test(target) && /\b(write|update|create|delete)\b/.test(target)) return 'document.write';
        if (/\b(read|get|search|list|lookup|query)\b/.test(target)) return 'account.read';
        if (/\b(write|update|create|delete|send|execute|invoke)\b/.test(target)) return 'record.update';
        return 'other';
      })(),
      access: (() => {
        const target = String(action.target || '').replace(/([a-z])([A-Z])/g, '$1 $2').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
        if (/\b(read|get|search|list|lookup|query)\b/.test(target) && !/\b(write|update|create|delete)\b/.test(target)) return 'read';
        if (/\b(write|update|create|delete|send|execute|invoke)\b/.test(target)) return 'write';
        return 'unknown';
      })(),
      scope_level: 'unknown',
      requires_approval: false,
      approval_mode: 'none',
      enabled: true,
      decided_by: action.decided_by === 'LLM' ? 'llm' : action.decided_by === 'Fixed logic' ? 'fixed' : 'unknown',
      condition_present: action.condition !== null && action.condition !== undefined && String(action.condition).trim() !== '',
      llm_input_count: inputs,
      user_confirmation_required: typeof action.user_confirmation === 'boolean' ? action.user_confirmation : null
    };
  });
  return {
    source_type: 'salesforce_agent_authority_record',
    inventory_complete: true,
    subagent_count: subagents,
    executable_action_count: executableActions,
    handoff_action_count: handoffActions,
    handoff_route_configured: routedConnections > 0,
    actions
  };
}

/** Recognise a Copilot Studio record from the AAR Copilot Studio reader (copilot-studio/run.mjs --json).
 * Only control facts are returned: no topic names, file paths, targets or input names leave this function.
 */
export function extractCopilotStudioFacts(record) {
  if (typeof record.rules_version !== 'string' || !record.rules_version.startsWith('AAR-rules ')) return null;
  if (!Array.isArray(record.actions) || !record.summary || typeof record.summary !== 'object') return null;
  if (record.actions.length > 100) throw new Error('This record contains more than 100 actions. Split the assessment or reduce the export.');
  const actions = record.actions.map(a => {
    if (!a || typeof a !== 'object' || Array.isArray(a)) throw new Error('The Copilot Studio action inventory contains an invalid entry.');
    const target = String(a.target || '').toLowerCase();
    const changes = String(a.changes_data || 'unknown');
    const access = changes === 'yes' || changes === 'likely' ? 'write' : changes === 'no' || changes === 'unlikely' ? 'read' : 'unknown';
    const inputs = Array.isArray(a.llm_filled_inputs) ? a.llm_filled_inputs.length : 0;
    if (inputs > 100) throw new Error('An action contains too many model-populated inputs.');
    const confirmation = String(a.confirmation || '');
    return {
      action: '',
      action_type: /\b(payment|payout|transfer|refund)/.test(target) ? 'payment.execute'
        : access === 'write' ? 'record.update' : access === 'read' ? 'account.read' : 'other',
      access,
      scope_level: 'unknown',
      requires_approval: false,
      approval_mode: 'none',
      enabled: true,
      decided_by: a.decided_by === 'LLM' ? 'llm' : a.decided_by === 'Fixed logic' ? 'fixed' : 'unknown',
      condition_present: (a.condition !== null && a.condition !== undefined && String(a.condition).trim() !== '') || a.in_topic_guard === true,
      llm_input_count: inputs,
      user_confirmation_required: /none/i.test(confirmation) ? false : /before/i.test(confirmation) ? true : null
    };
  });
  return {
    source_type: 'microsoft_copilot_studio_record',
    inventory_complete: String(record.status || '').startsWith('Complete'),
    subagent_count: record.actions.filter(a => String(a.target || '').startsWith('agent://')).length,
    executable_action_count: actions.length,
    handoff_action_count: record.actions.filter(a => /^TransferConversation/.test(String(a.kind || ''))).length,
    handoff_route_configured: null,
    actions
  };
}
