# Auctor Architecture Baseline v2
## Authority Execution: identity, passports, policy, exposure and runtime enforcement

**Status:** Proposed engineering baseline  
**Date:** 30 November 2026  
**Implementation status:** Specification only. Nothing in this document is represented as implemented.

## 1. Executive decision

Auctor is to evolve into **Authority Infrastructure for AI Agents**: a deterministic control plane that establishes whether a particular authenticated agent, acting for a particular principal and tenant, may perform a defined action against a defined resource, under a defined policy and exposure limit, at a particular point in time.

**Product proposition:** Authority before action. Verify who is acting, what they are authorised to do, what limits apply, and retain defensible evidence of the decision.

Auctor is not an agent framework, LLM, identity provider, model safety classifier or money-movement system. It controls the authority envelope within which a relying system may permit an action.

### Release sequence

| Release | Capability | Exit condition |
|---|---|---|
| R2 | Authenticated identity and Passport Registry | Signed active passport bound to verified tenant, principal, agent and deployment |
| R3 | Versioned Policy Registry and deterministic evaluation | Reproducible decision against immutable approved policy and passport versions |
| R4 | Cross-Mandate Exposure Ledger | Concurrent requests cannot reserve more than available limit; lifecycle is auditable |
| R5 | Runtime Authority Gateway | Relying system obtains a short-lived grant and safely completes or reconciles an action |
| R6 | Enterprise integrations and operational evidence | Identity, key management, monitoring and integrations are production hardened |

Do not build the ledger ahead of identity and passport verification. A ledger must not authorise actions independently of verified identity and authority.

## 2. Non-negotiable invariants

1. **Identity is established, not asserted.** Caller-supplied tenant, principal, agent or deployment identifiers are claims until bound to a verified credential.
2. **Authority is explicit and bounded.** Permission is constrained by tenant, principal, agent, deployment, environment, action, resource, time and exposure.
3. **No implicit inheritance.** A child delegation cannot exceed parent scope, time window, resource limits or exposure.
4. **Immutable history.** Passport, policy, decision and ledger events are append-only. Corrections create new versions or compensating events.
5. **Fail closed.** Missing identity, stale policy, invalid signature, unavailable registry, ambiguous ledger state or failed verification means no new authorisation.
6. **Idempotent effects.** Retries with the same idempotency key cannot create duplicate reservations or commits.
7. **Concurrency safety.** Simultaneous requests cannot consume the same remaining exposure.
8. **No false atomicity claim.** Auctor cannot atomically commit its database transaction and an external side effect. Uncertainty must be represented and reconciled.
9. **Decision reproducibility.** Every decision identifies exact passport, policy, evaluator, schema versions and evidence digests.
10. **Least data.** Store only identity and decision metadata needed to enforce and evidence authority. Sensitive task payloads remain with the relying system by default.
11. **Tenant isolation.** Every read, write, key lookup and event query is tenant-scoped and tested against cross-tenant access.
12. **No claim beyond evidence.** A signed receipt proves integrity and origin within its trust model, not source truth or that an external action occurred.

## 3. Target logical architecture

| Component | Responsibility |
|---|---|
| Identity Adapter | Validate supported workload credentials and derive canonical identity |
| Trust and Key Registry | Resolve trusted issuers, signing keys, key status and rotation history |
| Passport Registry | Store immutable passport versions and lifecycle events |
| Delegation Validator | Validate parent-child scope and delegation continuity |
| Policy Registry | Store immutable policy packs, approvals and effective windows |
| Deterministic Evaluator | Evaluate identity, passport, policy, action and limits |
| Exposure Ledger | Reserve, commit, release and expire bounded exposure |
| Runtime Gateway | Orchestrate verification, evaluation, reservation and action handshake |
| Receipt Service | Produce signed, digest-bound evidence |
| Reconciliation Worker | Resolve uncertain downstream outcomes and expired reservations |
| Audit Event Store | Retain append-only security and lifecycle events |

The initial deployment should remain a modular application with clear trust and transaction boundaries. Do not introduce distributed microservices prematurely. Split components only when scaling, isolation or operational ownership justifies it.

### Request path

1. Relying system calls the Gateway over TLS.
2. Identity Adapter validates workload credentials and derives tenant, principal, agent and deployment identity.
3. Passport Registry resolves the active passport for that exact identity tuple and environment.
4. Trust Registry verifies issuer signature, key status, passport version and lifecycle state.
5. Delegation Validator checks the complete principal-to-agent chain and scope containment.
6. Policy Registry resolves exactly one active policy version.
7. Deterministic Evaluator checks scope, controls, time and exposure conditions.
8. Exposure Ledger atomically reserves capacity where required.
9. Gateway returns a short-lived, audience-bound grant and decision receipt.
10. Relying system performs the action and reports outcome using the same execution ID and idempotency key.
11. Ledger commits/releases or marks the outcome uncertain for reconciliation.
12. Receipt Service seals decision and lifecycle evidence.

A non-reserving preflight result must be labelled **ASSESSMENT ONLY** and must never be accepted as permission to execute.

## 4. Release 2 — Identity and Passport Registry

### Canonical identity tuple

Every runtime decision is bound to:
- tenant ID
- principal ID: accountable human or service principal
- agent ID: logical agent identity
- deployment ID: specific deployed workload
- environment: development, test, staging or production
- issuer ID and issuer-scoped credential subject

The tuple is derived from validated credentials and trusted mappings. A mismatch between request-body identifiers and verified identity is a hard rejection and security event.

### Initial credential profiles

**OIDC workload identity (recommended first profile):**
- Validate signature, issuer, audience, expiry, not-before and subject.
- Pin or allow-list issuers and signing algorithms.
- Validate required claims and map subject to canonical identity.
- Reject unexpected audience, issuer or algorithm.
- Bound key-cache freshness and handle key rotation/unknown key IDs safely.

**mTLS workload identity (subsequent profile):**
- Validate client certificate chain against configured trust anchors.
- Check validity, SAN mapping and revocation policy.
- Bind certificate identity to the same canonical identity tuple.
- Define certificate rotation and overlap windows.

**Registered signed workload assertion (controlled fallback):**
- Require registered issuer, asymmetric signature, audience, issued-at, expiry, unique token ID and replay protection.
- Never accept a self-signed assertion from an unregistered issuer.

Implement one production-grade profile first. Do not present all identity profiles as supported until each is built and tested.

### Trust and key registry

Minimum records: issuer ID, tenant scope, credential profile, allowed algorithms, key ID, public key, activation/retirement times, key status, key purpose, rotation lineage and operator approval event.

Private signing keys must not be stored in source code, committed environment files or plaintext application tables. Production signing must use managed KMS/HSM or equivalent custody. Tests may inject a signing interface.

### Replay, revocation and failure

Validate issuer, audience, subject, issued-at, not-before, expiry and unique token ID where supported. Use replay protection for one-time assertions. Unknown issuer, revoked key, invalid signature, expired credential or unresolved identity mapping means reject. Cached identity results must not outlive configured freshness.

### Passport lifecycle

States: DRAFT, PENDING_APPROVAL, ACTIVE, SUSPENDED, REVOKED, EXPIRED and SUPERSEDED.

Transitions are explicit, authorised and audited. REVOKED is terminal. Reinstatement requires a new passport version. SUSPENDED may return to ACTIVE only through an approved evidenced transition and only within the original validity window.

Passports are immutable, signed, versioned records. Each later version references its immediate predecessor and fingerprint. Issuer and approval signatures are distinct. Issuer, approver and reviewer independence is enforced. Revocation and suspension are signed lifecycle events referencing the passport fingerprint.

### Delegation rules

- Parent delegation exists and is valid at decision time.
- Child action/resource scopes are subsets of parent scopes.
- Child validity is contained within parent validity.
- Child quantity/exposure does not exceed parent remaining delegated authority.
- Delegation depth and active descendants are bounded.
- Cycles, duplicate links, missing parents and ambiguous paths are rejected.
- Revoked or suspended ancestors invalidate all descendants.

A passport is not active merely because its own dates are valid. The complete chain and trust path must validate at decision time.

### Release 2 exit criterion

Auctor can reliably answer, with verifiable evidence: **Is this exact authenticated workload covered by a valid, active and correctly delegated passport right now?**

The first implementation slice is OIDC identity, canonical identity mapping, issuer/key registry interfaces, passport persistence, immutable versions, lifecycle events and a read-only verify-authority endpoint. Do not add ledger reservations or live execution permission in this slice.

## 5. Release 3 — Policy Registry and deterministic evaluation

Policy packs have DRAFT, PENDING_APPROVAL, ACTIVE, SUSPENDED and RETIRED states. A version is immutable after activation. Changes create a new version with predecessor fingerprint, independent approval and effective-from timestamp.

Policy resolution uses tenant, environment, action, resource class and applicable operating context. Precedence is explicit. If zero or multiple policy packs match and deterministic selection cannot produce exactly one, fail closed.

Every decision records:
- decision ID and outcome: ALLOW, HOLD or DENY
- stable reason codes and rule IDs
- verified identity tuple and credential profile
- passport ID/version/fingerprint and delegation-chain fingerprint
- policy pack ID/version/fingerprint
- evaluator and ruleset versions
- action/resource and normalised scope
- requested, available and reserved exposure
- decision timestamp and expiry
- idempotency/execution correlation IDs
- evidence digests and receipt schema version

A bare ALLOW is insufficient for execution. Execution permission must include a valid reservation reference or explicitly state assessment-only.

The decision plane contains no LLM calls. Inputs are normalised; schemas, evaluator and policy versions are pinned; decision time is explicit; reason codes are stable. Identical canonical inputs and versions must yield identical outcomes.

## 6. Release 4 — Cross-Mandate Exposure Ledger

### Purpose and account model

The ledger prevents aggregate authority being exceeded across mandates, agents or deployments. It tracks bounded exposure such as transaction value, spend, credit, quota or another defined unit. It does not move money or perform the underlying action.

Each account defines tenant, authority scope, exposure key, unit/precision, limit, effective window, source authority, available/reserved/committed totals, version and lifecycle metadata. Never mix unlike units or currencies. Monetary values use integer minor units or rigorously specified decimal arithmetic, never binary floating point.

### Atomic reservation

Reservation is a single database transaction with serialisable semantics or an equivalent proven atomic conditional update:

1. Validate active account and effective window.
2. Check idempotency record for tenant, caller and operation.
3. Lock or atomically compare-and-swap account version.
4. Compute available = limit - committed - active reserved.
5. Reject if requested amount exceeds available.
6. Insert reservation and immutable RESERVED event.
7. Update reserved total and account version.
8. Persist idempotent response.
9. Commit.

The database transaction is the concurrency boundary. Application-level read-then-write logic or in-process locks are not sufficient.

### Reservation state machine

- RESERVED: capacity held for a bounded time.
- COMMIT_PENDING: downstream action initiated; outcome not confirmed.
- COMMITTED: authenticated relying system confirms success with valid evidence.
- RELEASED: action did not occur or was cancelled before execution.
- EXPIRED: reservation expired before execution was initiated.
- UNCERTAIN: downstream outcome cannot yet be established; capacity remains held.
- RECONCILED_COMMITTED: independent reconciliation confirms action occurred.
- RECONCILED_RELEASED: independent reconciliation confirms action did not occur.

Enforce transitions in the ledger service. COMMITTED and final reconciled states are terminal. Historical events are never mutated.

Commit requires matching reservation, execution ID, idempotency key and authenticated confirmation. Release requires evidence the action was not performed or was cancelled before the side effect. Expiry is allowed only while RESERVED. Once execution may have started, mark UNCERTAIN rather than automatically releasing capacity. Late success is accepted idempotently when supported by valid evidence. Duplicate callbacks return the original result.

### Idempotency and database constraints

Scope idempotency by tenant, relying party, operation type and key. Store canonical request digest, operation status, reservation/execution ID, original response and timestamps. Reuse of a key with a different digest is a conflict and security event.

Enforce unique idempotency tuple, unique reservation/execution IDs in tenant scope, foreign keys, non-negative amounts, explicit units and tenant-scoped indexes. State transitions occur only through controlled service operations. A periodic integrity job recomputes totals from events and reports discrepancies; it never silently repairs them.

### Distributed side-effect boundary

Auctor cannot guarantee exactly-once execution across an external system. It can provide at-most-once reservation within Auctor, unique execution IDs, durable intent, authenticated callbacks, UNCERTAIN state and reconciliation. The relying system must enforce execution ID/idempotency where possible. If it cannot, duplicate side effects cannot be prevented by Auctor alone.

## 7. Release 5 — Runtime Authority Gateway

Proposed logical endpoints, subject to alignment with existing API conventions:

| Endpoint | Purpose |
|---|---|
| POST /v1/authorisations/assess | Evaluate authority; assessment only, no reservation |
| POST /v1/authorisations/reserve | Evaluate and atomically reserve exposure |
| POST /v1/executions/{execution_id}/started | Declare execution start; idempotently enter COMMIT_PENDING |
| POST /v1/executions/{execution_id}/outcome | Authenticated success/failure/unknown callback |
| POST /v1/reservations/{reservation_id}/cancel | Cancel only where state permits safe release |
| GET /v1/authorisations/{decision_id} | Retrieve tenant-authorised decision and receipt |

These are proposed contracts, not existing routes.

### Grant token

A grant is a short-lived signed capability containing issuer/key ID, audience/relying party, tenant/principal/agent/deployment references, passport and policy fingerprints, action/resource scope, exposure amount/unit, reservation/execution IDs, idempotency digest, issued-at/not-before/expiry and unique token ID.

It is not a general bearer permission. It is audience-bound, narrowly scoped, short-lived and single-execution. Relying systems validate signature, audience, expiry, scope and reservation status. Use proof-of-possession binding where feasible.

### Failure behaviour

| Failure | Required behaviour |
|---|---|
| Identity validation unavailable | No authorisation; fail closed |
| Passport/policy registry unavailable | No new execution grant |
| Ledger unavailable | No exposure-backed grant |
| Crash before reservation commit | Transaction rolls back; retry same key |
| Crash after reservation commit before response | Retry returns same reservation/grant |
| Timeout before execution begins | Retain reservation until safe cancellation/expiry |
| Timeout after action may have started | UNCERTAIN; do not release automatically |
| Duplicate callback | Return prior result; no duplicate ledger event |
| Missing callback | Reconciliation; retain reserved exposure |
| Signing key compromised | Revoke key, invalidate affected grants and suspend impacted trust path |

## 8. Evidence, audit and privacy

Every state-changing operation emits an append-only event containing event ID/type, tenant, actor identity, target/version, event/effective times, correlation/request/idempotency/execution IDs, previous/resulting state, canonical payload digest and signing key ID/signature where applicable.

Decision receipts bind decision to passport, policy, evaluator, reservation and evidence digests. Ledger receipts bind each transition to reservation and account. Receipts prove that Auctor recorded and signed a statement and that it has not changed under the relevant cryptographic assumptions. They do not independently prove source-document truth, identity beyond the credential trust chain, or that an external action occurred.

External outcome evidence must be attributable to an authenticated relying party and, for high-risk actions, independently reconcilable.

Do not ingest prompts, full conversations or task payloads by default. Use pseudonymous references where possible. Separate identity mapping from decision evidence. Define retention by record class. Never log bearer tokens, private keys, raw certificates or sensitive business payloads. Apply TLS, encryption at rest, tenant isolation, RBAC/ABAC, separation of duties, managed key custody, rate limiting, replay prevention, dependency/security scanning and structured security events.

Registry caches require bounded staleness and explicit revocation semantics. Ledger writes require strong consistency; eventually consistent replicas must not be used for reservation decisions. Health checks distinguish liveness from readiness.

## 9. Logical data model

Proposed entities:
- tenants, principals, agents, deployments
- identity_issuers, trusted_keys, identity_bindings
- authority_passports, passport_versions, delegation_links, passport_lifecycle_events
- policy_packs, policy_versions, policy_approvals
- ledger_accounts, ledger_reservations, ledger_events, idempotency_records
- authorisation_decisions, execution_intents, execution_outcomes
- evidence_objects, audit_events

Every tenant-owned row carries tenant ID. Enforce tenant scoping in repository/service boundaries and, where supported, database row-level security. Cross-tenant references must be prevented by foreign keys and service validation, not merely hidden in the UI.

## 10. UI and product experience

Keep the public-facing product simple. The complexity belongs in the engine and technical evidence.

**Hero:** Authority Before Action.  
**Supporting line:** Know what an AI agent is authorised to do before it acts.  
**Primary action:** Verify an agent  
**Secondary action:** Explore a decision

Three product panels:

1. **Verify Authority** — Who authorised this agent? Identity, delegation, passport status and scope.
2. **Assess Controls** — Can it operate within the rules? Versioned policy, deterministic checks and exposure limits.
3. **Prove Decisions** — What evidence supports the outcome? Decision provenance, reservations, execution outcomes and signed receipts.

Avoid internal jargon on the marketing surface. Use plain language, progressive disclosure and clear status explanations. Do not imply live identity verification, runtime blocking or ledger enforcement until those releases are implemented and tested.

## 11. Acceptance and adversarial test plan

All releases require unit, integration, API, migration, concurrency, security and regression tests in CI with retained reproducible outputs.

### Release 2
- Valid OIDC token accepted only for registered issuer and expected audience.
- Wrong issuer, audience, subject, algorithm, expiry or not-before rejected.
- Unknown key ID, revoked key and stale metadata handled safely.
- Caller-supplied identity mismatch rejected and audited.
- Passport signature tampering rejected.
- Cross-tenant, wrong-agent, wrong-deployment and wrong-environment passport rejected.
- Expired, suspended, revoked and superseded passport rejected.
- Revoked ancestor invalidates descendants.
- Child scope wider than parent rejected.
- Issuer/approver/reviewer conflicts rejected.
- Concurrent lifecycle changes produce deterministic outcomes.
- Key rotation overlap and emergency revocation tested.

### Release 3
- Activated policy mutation rejected.
- Missing predecessor or incorrect fingerprint rejected.
- Future policy not applied early; retired policy not selected.
- Missing or ambiguous policy resolution fails closed.
- Approval separation-of-duties enforced.
- Identical canonical inputs and versions produce identical decisions.
- Stable reason codes and rule IDs preserved.
- Policy rollback is a new approved version.

### Release 4
- Concurrent requests competing for final capacity never exceed limit.
- Duplicate idempotency key returns same reservation.
- Same key with different payload returns conflict.
- Cross-tenant access and unit/currency mismatch rejected.
- Duplicate commit callback does not double count.
- Release after commit rejected.
- RESERVED expiry releases capacity exactly once.
- Expiry after execution start does not release; state becomes UNCERTAIN.
- Timeout after external success retains exposure until reconciliation.
- Late success callback reconciles idempotently.
- Reconciliation emits auditable compensating event.
- Totals recompute exactly from immutable events.
- Crash injection at transaction boundaries leaves no partial reservation.
- Database isolation and lock behaviour tested under realistic concurrency.

### Release 5
- Assessment-only grant cannot execute.
- Wrong audience, agent, deployment, action, resource or amount rejected.
- Expired, replayed, revoked-key and altered grant rejected.
- Valid reservation required before execution.
- Execution intent cannot change after reservation.
- Callback authentication and idempotency enforced.
- Timeout/callback-loss reconciles safely.
- Dependency outage fails closed.
- Rate limits and abuse cases tested.
- End-to-end audit links identity → passport → policy → decision → reservation → outcome → receipt.

### Regression gates
- All Authority Foundation v1 tests remain green.
- Existing engine, assurance, privacy, API, database and SEAL v1 behaviour remains compatible unless separately reviewed migration is approved.
- No receipt schema change without explicit versioning and migration tests.
- No production deployment from a feature branch.
- No merge with unresolved critical/high security findings.
- Independent review before enabling a live action adapter.

## 12. Delivery discipline and non-goals

1. Keep Authority Foundation v1 isolated in its current draft PR until independently reviewed and accepted.
2. Implement each release on a dedicated feature branch and small reviewable PR.
3. Start with migrations and domain/service contracts; do not combine identity, ledger and UI rewrites.
4. Keep the decision plane free of LLM calls and network-dependent policy interpretation.
5. Use a transactional relational store for ledger semantics; never rely on in-process locks or read-modify-write.
6. Add CI gates before runtime enforcement.
7. Preserve a known-good release tag and rollback procedure for every deployment.
8. Test migrations forward and backward compatibility; avoid destructive schema changes.
9. Maintain a release evidence pack: commit SHA, dependency lock, test output, security scan, migration result, deployment ID and smoke-test evidence.

Explicit non-goals:
- No arbitrary agent-code execution.
- No replacement for organisational IAM/IdP.
- No money movement or settlement.
- No inference of legal authority from natural-language documents without separately validated ingestion and approval.
- No exactly-once external execution claim.
- No claim of deployed-agent authenticity until a supported workload identity profile is operational.
- No claim of live policy enforcement until Gateway and relying-system contract are implemented and independently tested.

## 13. Decision record

- **ADR-001:** Position Auctor as Authority Infrastructure for AI Agents.
- **ADR-002:** Verify workload identity through registered trust profiles; caller-supplied identifiers are insufficient.
- **ADR-003:** Passports and policies are immutable, signed, versioned records with explicit lifecycle events.
- **ADR-004:** Runtime decisions are deterministic and version-pinned.
- **ADR-005:** Exposure reservations are transactional and strongly consistent.
- **ADR-006:** External side effects use execution handshake and uncertainty/reconciliation; no exactly-once claim.
- **ADR-007:** Fail closed when required trust, policy or ledger dependency cannot be verified.
- **ADR-008:** UI presents three simple jobs: Verify Authority, Assess Controls, Prove Decisions.

**Approval status:** Proposed baseline for engineering review. Implementation proceeds through separately tested release slices.
