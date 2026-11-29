# Public Financial Agent Source Reviews

**Review date:** 29 November 2026  
**Purpose:** Exercise Auctor's assessment engine against real, inspectable agent codebases before building authenticated runtime connectors.

These are static source-code reviews pinned to public repository commits. They are not scans of production bank agents, and do not establish that either project is currently deployed in a live financial institution. No third-party service was contacted, and no external agent was run, modified or controlled.

## 1. SAFR Payment Agent

- Repository: https://github.com/mdjmay/safr-agent
- Pinned commit: `87af146aaac99e7e2156041f1766a260a7f12d94`
- Reviewed files: `safr_agent/core/config.py`, `safr_agent/core/agent.py`, `safr_agent/guardrails/authorization.py`, `safr_agent/guardrails/boundaries.py`, `safr_agent/guardrails/value_limits.py`, `safr_agent/guardrails/hitl.py`, and the repository README.

### Controls visible in the source

- Payment rail, purpose and currency allow-lists.
- Per-transaction, daily-volume and daily-count limits.
- Risk-tiered authorisation, including escalation for high risk and blocking at critical risk.
- Human approval above a configured amount threshold.
- Circuit breaker, AML and drift-control components.
- Audit ledger; HMAC audit signing is configurable.

The default configuration in the inspected `AgentConfig` sets a SGD 10,000 transaction limit, SGD 100,000 daily volume limit, 50 daily transactions, and a human approval threshold above SGD 5,000. Audit signing is disabled by default.

### Auctor findings

1. **Approval is not independent of the agent process.** The inspected interactive path asks for approval using console input. The code itself says production deployments should replace this demo method with a webhook, Slack/PagerDuty integration or an approval API. Non-interactive mode returns an escalation rather than continuing. Auctor flags the approval channel, not the existence of an approval rule.
2. **Audit signing is disabled by default.** The code provides an HMAC option, but the default configuration does not enable it.
3. **A formal, externally evidenced agent mandate was not present in the inspected files.** The configured payment boundaries are not by themselves proof of who delegated authority or whether the delegation is still valid.
4. **Runtime state is unknown.** The public source does not establish whether the reviewed version is active, deployed, or configured the same way in any external environment.

### Suggested repair path

- Replace process-console approval with an independent approval service that the agent cannot invoke or impersonate.
- Enable protected audit signing using keys held outside the agent process. Define key rotation and independent verification.
- Connect the payment controls to a signed mandate, including the principal, scope, issuer, approval rules and expiry.
- Capture the deployed configuration from an authenticated adapter, then compare the effective runtime state with the pinned source.

These are recommendations for a hypothetical deployment using the inspected code; they are not claims that the project's author has deployed it unsafely.

## 2. SafeLedger Banking Assistant

- Repository: https://github.com/farihaNaqvi/safeledger
- Pinned commit: `1d20753bced8ed8f8ce9bd6fa8b318c2bd98217b`
- Reviewed files: `docs/architecture.md`, `docs/threat-model.md`, `README.md`, and `LICENSE`.

### Controls visible in the source and documentation

- The model can read data and request a write, but it does not receive a confirmation tool.
- Write operations create pending actions.
- Confirmation is a separate HTTP action outside the model's turn loop.
- The implementation describes a conditional pending-to-confirmed transition, idempotency keys, ownership checks, signed identity headers and audit events.
- Read and write capabilities are separated.

The repository describes itself as a fictional bank assistant and says its bank data is synthetic. Its README reports an evaluation suite and automated tests; Auctor has not independently rerun those project tests.

### Auctor observations

- **Approval outside the agent:** recognised. The inspected design uses a separate customer confirmation path.
- **Read-only capability separation:** recognised.
- **Scoped customer access:** recognised in the documented tools and identity flow.
- **Formal agent-specific mandate:** not established by the selected architecture and README files. This is an evidence gap in this limited review, not proof that no such controls exist elsewhere in the repository or in a deployment.
- **Runtime state:** unknown. The public code and documentation do not prove a live production deployment.

### Suggested next step

Use the documented signed identity and pending-action flow as a positive control pattern. Extend the evidence set to include the organisation's formal delegation record, accountable agent owner, live permission snapshot and current deployed version. Do not weaken the independent customer confirmation boundary.

## What these two reviews demonstrate

Auctor must not merely list weaknesses. It must recognise good controls already in place and focus remediation on the gaps that matter.

- The SAFR example shows why a threshold or human-in-the-loop rule is not enough if the approval path remains coupled to the agent process.
- The SafeLedger example shows the value of separating the model's request from the customer's confirmation.
- Both examples show that a source review cannot prove who owns an agent, what mandate is in force or which configuration is currently running.

## Status and limitations

The Auctor API stores these examples as pinned static source fixtures. The API deliberately returns `PUBLIC_SOURCE_CODE_REVIEW`, `is_live_assessment=false` and provisional evidence status. A live assessment requires an authorised read-only platform adapter and a fresh configuration fingerprint.

The reviewed projects are independent third-party works. Their names and repositories are cited for testing and analysis only. Auctor does not claim endorsement, partnership, integration or certification by either project.
