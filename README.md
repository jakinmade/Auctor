# Auctor

**Independent Authority Assurance for AI Agents.**

Auctor compares what an AI agent can do with the authority it has been delegated. It identifies control gaps, explains the smallest safe corrective action and helps an organisation evidence that the gap has been addressed.

**Keep the agents. Improve the control. Prove the result.**

Auctor is an assurance product with a deterministic assessment engine. The current public build is a privacy-first assessment demonstrator, not a live runtime execution gateway.

## Product boundary

### Implemented in the current build

- **Deterministic assessment:** evaluates supplied authority and exposure facts and returns ALLOW, HOLD or DENY with stable reason codes. ALLOW means the supplied facts passed the current checks. It is not a reservation or external execution authorisation.
- **Agent assurance:** deterministic checks for mandate validity, capability scope, tools, approvals, evidence freshness and related control gaps.
- **Framework tags:** each finding lists the frameworks it relates to (OWASP LLM03 Excessive Agency, OWASP Agentic Top 10, Singapore agentic AI framework, agent inventory practice). These are references, not compliance claims.
- **Before-and-after comparison:** `POST /api/v1/seal/compare` checks two receipts are unaltered and reports findings resolved, still open and new, with a repeatable comparison digest.
- **Browser privacy minimisation:** the manual import path extracts de-identified control facts in the browser before submission.
- **SEAL evidence receipt:** portable JSON with de-identified assessment facts, a SHA-256 integrity hash, a reproducible assessment digest and optional Ed25519 signature.
- **AAR/ACR import:** extracts capability facts from supplied configuration exports, including Agentforce AAR records. Copilot Studio solution exports (.zip or folder) are read in the browser by a port of the AAR Copilot Studio reader (`web/cs-reader.js`); a parity test checks it produces the same record as the original on Microsoft's public samples. Nothing from the export is uploaded. It does not prove that an export is authentic or matches a deployed runtime.

### Authority Foundation v1

- **Authority Passport domain model:** immutable, validated, versioned passport and delegation-chain records.
- **Policy/control definitions:** versioned control and policy-pack structures with explicit evidence, outcomes and decision effects.
- **Decision provenance contract:** typed references to passport, policy, control-pack, adapter, engine, receipt and evidence versions.
- These are validated domain contracts only. They are not yet wired into live assessment endpoints, persisted as an authority registry or attached to every decision/SEAL receipt.

### Planned, not implemented

- **Cross-Mandate Ledger:** atomic shared reservations, commits, releases, expiry, idempotency, concurrency safety and reconciliation.
- **Runtime authority enforcement:** authenticated runtime identity, live policy evaluation and blocking/holding actions before execution.
- **Intent-to-Control:** governed conversion of approved organisational policy into versioned executable controls.
- **Enterprise adapters and monitoring:** authenticated platform connections, runtime drift detection and operational monitoring.

## First vertical: financial services

The demonstrator uses synthetic exposure fixtures to show how proposed actions can be assessed against separate mandates and shared limits. These are pre-flight evaluations against supplied snapshots, not atomic reservations.

The deterministic evaluator returns:

- **ALLOW** when the supplied facts pass the current checks;
- **HOLD** when mandatory evidence is missing, stale, ambiguous or unavailable;
- **DENY** when an explicit authority or limit rule is breached.

An ALLOW response does not reserve capacity, prevent concurrent over-allocation, move money or authorise an external system to execute. The relying institution remains responsible for its own transaction controls and final execution.

## Architecture principles

- Lightweight modular monolith, not premature distributed microservices.
- Deterministic decision plane. No LLM makes binding authorisation decisions.
- Financial concepts belong in a vertical adapter/control pack, not the universal core.
- Exact money arithmetic using integer minor units and explicit currency.
- Fail closed: missing or stale mandatory evidence must never become ALLOW.
- Version passports, policies, adapters, decision contracts and evidence receipts.
- Privacy by default: the manual import is minimised in the browser; raw source exports are not sent to the assessment API.
- No unnecessary custody of raw snapshots, identifiers, credentials or source payloads.
- Treat transactional reservations, idempotency and replay protection as target architecture until implemented and tested.

## User journey

**Inspect → Correct → Prove**

The user selects or imports an agent configuration. The browser minimises the source into an allow-listed assessment contract. Auctor assesses those de-identified facts and returns findings with plain-English explanations and guidance-only corrections. The user makes any authorised change outside Auctor, then submits fresh evidence for re-assessment and a new SEAL receipt.

The current build does not automatically correct, pause or modify third-party agents. Manual snapshots remain provisional unless source and freshness are independently authenticated. Public repository examples are static code reviews, not live production scans.

## Privacy and SEAL

The original source file is examined in the browser. Names and identifiers are replaced or excluded; tool names become neutral references; resource scopes are generalised; credentials, personal details, network addresses and free text are excluded from the allow-listed assessment contract.

The SEAL endpoint rejects raw fields and does not persist the assessment or receipt. The user downloads the JSON receipt. When a dedicated Ed25519 key is configured, the receipt is signed and can be independently verified. Without that key, the build labels the receipt as hash-only demonstration output.

A valid hash or signature establishes integrity of the receipt relative to the trusted key and input digest. It does not prove the source evidence is true, complete, current or representative of a deployed runtime. See [Privacy Boundary](docs/PRIVACY-BOUNDARY.md) and [SEAL](docs/SEAL.md).

## Agent action gate and integrations

The public site includes a synthetic procurement agent that submits proposed purchases to `POST /api/v1/agent/action`. The endpoint invokes the sector-neutral deterministic evaluator using synthetic mandates and supplier exposure. It is deliberately non-executing: it does not reserve funds, create a durable transaction or call a payment provider.

A demonstration OpenAPI definition for the synthetic Copilot Studio path is in [the Swagger file](docs/copilot-studio/auctor-demo-swagger.json). Do not connect the unauthenticated synthetic endpoint to production agents. A production integration requires strong client authentication, tenant/principal binding, authoritative mandate and exposure feeds, replay protection, idempotency, durable audit evidence and an explicit downstream execution handshake.

## Build discipline

- Do not claim production readiness until tests, security review and deployment checks support it.
- Do not present placeholders or synthetic financial state as working security or live data.
- Every change must have regression tests.
- Protect the main branch with review and CI.
- Test concurrency, boundaries, stale data, revocation, rollback, settlement and failure modes before runtime-control claims.

## Current release baseline

**Baseline commit:** `181b0af` (2 December 2026), on top of the 30 November baseline `507861c`.

**Production deployment:** Railway deployment `4b746132-b524-4dff-8049-c882d7b20b47`, successfully deployed from this commit. The public site is a demonstration environment.

**Automated verification:** GitHub Actions run [46844302448](https://github.com/jakinmade/Auctor/actions/runs/46844302448) completed successfully against this exact commit. The suite reported 90 Python tests and 3 JavaScript ACR import tests passing, together with browser JavaScript syntax and example JSON validation.

**Reproducibility:** each SEAL receipt now carries an assessment digest. The same de-identified facts assessed under the same rules version always produce the same digest, and the verifier recomputes it. A repeatability run of 2,000 simulated agents, each assessed five times, produced identical findings and digests on every run; 5,000 simulated authority decisions, each evaluated five times, were identical and produced no ALLOW that the rules did not support. See [SEAL](docs/SEAL.md#assessment-digest-reproducibility).

**Authority Foundation v1** adds immutable passport, delegation, policy/control and decision-provenance domain contracts. These are validated domain contracts only. They are not wired into live assessment endpoints, persisted as an authority registry or attached to every decision/SEAL receipt. The existing decision engine, API routes and database schema remain unchanged; SEAL v1 gained an additive assessment digest on 2 December 2026, and earlier receipts still verify. See [Authority Foundation](docs/AUTHORITY-FOUNDATION.md).

**Release boundary:** Auctor is currently an independent agent-assurance and assessment demonstrator. It does not authenticate live agent workload identity, enforce passport policy at runtime, reserve shared exposure atomically, block external tool calls or execute transactions. The Cross-Mandate Ledger and runtime authority gateway remain future releases.

The next engineering stages are migration-safe passport and policy persistence, reproducible version-bound decision records and corresponding SEAL evidence, followed by the separately gated transactional ledger and authenticated runtime integrations. Concurrency, fault-injection, security and independent review gates remain mandatory before any runtime-control claim.
