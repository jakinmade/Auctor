# Auctor

**The Authority Engine for AI Agents**

Auctor is a sector-independent control engine that sits between an AI agent's intention and consequential action.

It establishes who is acting, whose authority is being used, what the agent may do, what resources or obligations the action may affect, and whether the action may proceed.

The first product vertical is **financial services**. The core engine must not be hard-wired to financial concepts.

## Product promise

**Know the agent. Establish its authority. Understand its exposure. Control its actions.**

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
7. **Verifiable Evidence** — signed decision receipts tied to exact policy, passport, ledger and engine versions.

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
- Data minimisation. Keep sensitive source records within the institution's trust boundary wherever possible.
- Test concurrency, boundaries, stale data, revocation, rollback, settlement, refunds and failure modes.

## Existing-agent health and repair

Auctor's primary commercial use case is to improve agents that organisations already have running. It inspects the agent's effective tools, permissions, mandate, resource scope, approval boundaries and evidence. It diagnoses issues in plain English, recommends the smallest safe correction, and revalidates the agent after an authorised change.

The current build includes:
- a deterministic assessment API;
- a calm Agent Health & Repair workflow in the front end;
- findings with severity, impact, proposed correction and verification steps;
- recognition of positive controls already present;
- pinned source-code review examples for [SAFR Payment Agent](https://github.com/mdjmay/safr-agent) and [SafeLedger](https://github.com/farihaNaqvi/safeledger).

**Important:** the public examples are static code reviews, not scans of production deployments. The current build does not yet connect to, pause or modify a third-party agent. See [Agent Health & Repair](docs/AGENT_HEALTH_AND_REPAIR.md) and [Public Agent Source Reviews](docs/PUBLIC_AGENT_SOURCE_REVIEWS.md).

## Initial user experience

The interface should answer four questions immediately:

1. **What is happening?**
2. **Is the agent authorised?**
3. **What is the impact?**
4. **What must happen next?**

Initial views:
- Overview: connected agents, authority status, exposure and exceptions.
- Agents: identity, mandates, permissions and evidence freshness.
- Controls: approved rules and their plain-English meaning.
- Decisions: ALLOW / HOLD / DENY, reason, financial impact and evidence.
- Remediation: only shown when a finding requires action.

## Build discipline

- Do not claim production readiness until tests, security review and deployment checks support it.
- No placeholder controls presented as working security.
- No mocked financial state presented as live data.
- Synthetic data must be clearly labelled.
- Keep a threat model, architecture decision records, test evidence and release notes.
- Every change must have tests. Protect main with review and CI as soon as practical.

## Current status

This repository is the greenfield starting point. The initial delivery is the smallest secure, tested vertical slice proving authority, shared exposure, deterministic decisions and a clean user experience.