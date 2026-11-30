# Auctor

**The independent assurance engine for AI agents.**

Auctor improves agents that organisations already have running. It inspects what an agent can do, compares its capabilities with delegated authority and operational controls, explains what needs to change, and helps the organisation prove that the change worked.

Auctor is designed to assess an agent without taking custody of its sensitive configuration. In the manual assessment path, the original export is minimised in the user's browser. The engine receives only de-identified control categories.

The first product vertical is **financial services**. The core engine must not be hard-wired to financial concepts.

## Product promise

**Keep the agents. Improve the control. Prove the result.**

Auctor is not:
- another agent framework or autonomous agent;
- a generic AI governance dashboard;
- a payment processor, bank ledger or accounting system;
- a language model making binding authorisation decisions.

Auctor is an independent, deterministic authority and exposure control service.

## Core capabilities

1. **Authority Passport** — principal, delegator, agent, operator, mandate, scope, validity, revocation and evidence provenance.
2. **Cross-Mandate Ledger** — shared reservations, commitments and consumption across agents using common authority or resource limits.
3. **Agent Exposure Intelligence** — combined impact of proposed actions across defined financial and non-financial resources.
4. **Intent-to-Control** — approved, versioned plain-English organisational instructions translated into explicit testable rules.
5. **Deterministic Decisioning** — ALLOW, HOLD or DENY with stable reason codes.
6. **Remediation and Revalidation** — explain findings, guide authorised correction, obtain fresh evidence and rerun checks.
7. **SEAL** — a portable JSON evidence receipt containing the de-identified assessment, redaction summary, SHA-256 integrity hash and an Ed25519 signature when a dedicated signing key is configured.

## First vertical: financial services

The first demonstrator should show multiple agents operating under separate mandates while sharing financial limits. Before an action is authorised, Auctor checks:

- the principal and delegation chain;
- agent identity and permissions;
- mandate validity and revocation;
- spend, category, supplier and period controls;
- combined exposure across agents;
- whether a required reservation can be made atomically.

An action is **ALLOW** only when all mandatory checks pass and any required reservation succeeds. Missing, stale, ambiguous or unavailable mandatory evidence returns **HOLD**. Explicit breaches or prohibitions return **DENY**.

Auctor does not move money. The relying institution remains responsible for final execution and settlement confirmation.

## Plain-English rule design

Rules must be readable by finance and operations users, not just developers.

Example:

> An agent may spend up to £2,000 on an approved supplier. All agents together may spend no more than £10,000 with that supplier in a rolling 30-day period. Any action that would exceed either limit must be held for approval.

Each rule must resolve to a structured, versioned representation with:
- scope and applicable principal;
- action and resource;
- threshold and currency/unit where relevant;
- period and boundary semantics;
- exclusions and exception path;
- evidence and freshness requirements;
- approver and activation timestamp.

No free-text instruction becomes binding policy without human review and approval. A language model may assist extraction, but never makes the final policy interpretation or decision.

## Architecture principles

- Lightweight, modular backend. Start with a modular monolith, not distributed microservices.
- Clean, accessible frontend. Calm visual hierarchy, minimal screens, no chat-first interaction.
- Deterministic decision plane. No LLM in the authorisation path.
- Explicit domain adapters. Financial concepts belong in a vertical adapter/control pack, not the universal core.
- Exact money arithmetic using integer minor units and explicit currency.
- ACID transactions for reservations and shared limits.
- Idempotency and replay protection on authorisation requests.
- Fail closed: missing or stale mandatory evidence must never become ALLOW.
- Version every policy, passport, adapter and decision contract.
- Signed receipts with secure key management. Never commit secrets or private signing keys.
- Privacy by default. The manual import is minimised in the browser; the engine receives fixed control categories, never the original agent export.
- No unnecessary custody. Do not store raw snapshots, identifiers, credentials or source payloads in application databases, files or task queues.
- Test concurrency, boundaries, stale data, revocation, rollback, settlement, refunds and failure modes.

## Agent lifecycle assurance

Auctor supports two assessment stages through the same deterministic control model:

- **Live-agent assurance (primary focus):** review an agent already in operation against its delegated authority, permissions, resource scope, approval boundaries and evidence. Manual snapshots remain provisional unless their source and freshness are independently authenticated.
- **Pre-live readiness review:** assess a proposed agent configuration before deployment. The readiness path checks the proposed mandate, tools, access, scope, ownership and approval design without treating an inactive agent as a runtime failure. Its receipt is explicitly labelled as a proposed-configuration review and does not claim to verify a deployed or running instance.

Both paths identify control gaps, recommend corrections for an authorised owner, and preserve the distinction between configuration review and authenticated runtime evidence.

Auctor's primary commercial use case remains improving agents that organisations already have running. It inspects the agent's effective tools, permissions, mandate, resource scope, approval boundaries and evidence. It diagnoses issues in plain English, recommends the smallest safe correction, and revalidates the agent after an authorised change.

The current build includes:
- a browser-side minimiser for JSON agent exports;
- a strict API contract that accepts only de-identified control categories;
- a deterministic assurance engine and plain-English remediation findings;
- recognition of positive controls already present;
- a JSON SEAL receipt with hash and Ed25519 signing support;
- an offline receipt verifier;
- pinned static code reviews of [SAFR Payment Agent](https://github.com/mdjmay/safr-agent) and [SafeLedger](https://github.com/farihaNaqvi/safeledger).

**Important:** public repository examples are static code reviews, not live production scans. Manual exports are not authenticated runtime evidence. The current build does not yet connect to, pause or modify a third-party agent. See [Agent Health & Repair](docs/AGENT_HEALTH_AND_REPAIR.md), [Privacy Boundary](docs/PRIVACY-BOUNDARY.md), [SEAL](docs/SEAL.md) and [Public Agent Source Reviews](docs/PUBLIC_AGENT_SOURCE_REVIEWS.md).

## Privacy-first SEAL assessment

The main product journey is a simple four-step framework:

**Inspect → Assess → Correct → Prove**

The user sees the browser-side redaction before choosing to submit. Agent and owner identity are replaced or excluded; tool and connector names become neutral references; resource scopes are generalised; credentials, personal details, network addresses and free text are excluded.

Only the de-identified allow-listed assessment contract reaches the Auctor SEAL endpoint. The endpoint rejects raw fields, does not persist the assessment or receipt to the database and returns a no-store JSON response.

The user downloads the SEAL JSON. When a dedicated Auctor Ed25519 key is configured, the receipt is signed and can be independently verified. Without that key, the build explicitly marks the receipt as hash-only demonstration output.

See [Privacy Boundary](docs/PRIVACY-BOUNDARY.md) and [SEAL](docs/SEAL.md) for the exact claims and limitations.


## Interactive agent action gate

The public site includes a synthetic procurement agent that submits proposed purchases to `POST /api/v1/agent/action`. The endpoint maps the request into Auctor's sector-neutral `ProposedAction`, resolves the synthetic mandate and supplier exposure, and invokes the same deterministic `evaluate_action` engine used by the existing simulation flow.

The endpoint returns `ALLOW`, `DENY` or `HOLD`, a reason code, an explanation and the relevant exposure figures. It is deliberately non-executing: it does not reserve funds, create a decision-history row or call a payment provider. All identities, mandates and exposure figures are synthetic demonstration fixtures. It is not an external Copilot Studio agent or a live financial integration.

### Microsoft Copilot Studio integration path

Copilot Studio can call REST APIs as agent tools, or use a Power Platform custom connector. Microsoft documents importing an API definition, configuring authentication, selecting the operations to expose, then publishing and connecting the tool. See [Microsoft's REST API tool guidance](https://learn.microsoft.com/en-us/microsoft-copilot-studio/agent-extend-action-rest-api) and [custom agent tools overview](https://learn.microsoft.com/en-us/microsoft-copilot-studio/add-tools-custom-agent).

For a demonstration connection, import [the Auctor Swagger 2.0 definition](docs/copilot-studio/auctor-demo-swagger.json). This specification targets the synthetic, non-executing endpoint only. For a real integration, expose a dedicated authenticated API contract for the action gate, publish an OpenAPI specification suitable for the target Copilot Studio experience, and configure OAuth 2.0 or a managed API credential. Do not expose the unauthenticated synthetic demonstration endpoint to production agents. A production gate also needs principal/tenant binding, request signing or strong client authentication, replay protection, idempotency, rate limits, authoritative mandate and exposure feeds, durable audit evidence, and an explicit downstream execution handshake. Auctor's ALLOW response is a decision, not permission to execute without the relying system's own transaction controls.

The current public site demonstrates the agent-to-engine call path with a local synthetic agent selector. It does not claim that a Copilot Studio tenant or Microsoft agent has already been connected.

## Build discipline

- Do not claim production readiness until tests, security review and deployment checks support it.
- No placeholder controls presented as working security.
- No mocked financial state presented as live data.
- Synthetic data must be clearly labelled.
- Keep a threat model, architecture decision records, test evidence and release notes.
- Every change must have tests. Protect main with review and CI as soon as practical.

## Current status

The 30 November 2026 release adds a distinct pre-deployment readiness path alongside the primary live-agent assurance journey, with stage recorded in the SEAL receipt. The public site presents a conceptual Authorise → Assure → Evidence overview only; proprietary implementation details and internal market-intelligence tooling are not disclosed.


This repository is the greenfield starting point. The initial delivery is the smallest secure, tested vertical slice proving authority, shared exposure, deterministic decisions and a clean user experience.