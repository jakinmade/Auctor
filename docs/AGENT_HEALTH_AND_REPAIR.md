# Auctor Agent Health & Repair

## Product position

Auctor's first job is to improve agents that organisations already have running.

It is an independent assurance and remediation layer. It does not require an organisation to replace its agent platform, model, orchestration framework or workflow engine.

The working lifecycle is:

1. **Discover** the deployed agent, owner, tools, connectors and effective permissions.
2. **Inspect** the actual live configuration and the evidence source.
3. **Assess** identity, delegation, mandate, tool access, data/resource scope, approval boundaries, exposure controls and evidence freshness.
4. **Diagnose** each gap in plain English, including the potential consequence.
5. **Remediate** by recommending the smallest safe correction.
6. **Approve** the change through the organisation's authorised control process.
7. **Revalidate** using a fresh platform snapshot and prove whether the issue is resolved.
8. **Monitor** later changes to the agent, its tools, credentials, policies and resource exposure.

## Current implementation boundary

The current release contains:
- a sector-independent agent snapshot model;
- deterministic rules for mandate status, expiry, action and tool scope, high-consequence actions, approval independence, wildcard resource scope, ownership and evidence provenance/freshness;
- plain-English findings with impact, recommended correction and verification steps;
- positive control observations, so the report recognises safeguards already present;
- a financial-services simulation and public source-code review fixtures.

The current release does **not**:
- connect to a real bank, customer tenant or production agent;
- discover running agents automatically;
- authenticate to an agent platform;
- change, pause, reconfigure or revoke an external agent;
- prove that code in a public repository is deployed;
- provide a production risk approval or certification.

Public repository samples are pinned to a specific commit and treated as static code evidence. They always remain provisional because they do not prove live runtime configuration.

## Remediation safety contract

Auctor may recommend a change. It must not silently grant additional authority, increase a limit, widen a permission, suppress a finding or mark itself as satisfied.

Any change that affects agent authority must:
- identify the authorised person or system responsible;
- show the exact proposed change and its scope;
- use a supported platform integration;
- require approval outside the agent being remediated;
- be recorded with the before and after configuration fingerprints;
- trigger a new evidence capture and deterministic assessment.

An agent cannot approve its own remediation. Auctor cannot call a correction successful until a fresh inspection demonstrates the intended state.

## Required evidence model

Every assessment must identify:
- agent and platform;
- principal and accountable owner;
- environment and deployed instance;
- mandate issuer, scope, issue date, expiry and revocation status;
- enabled tools, actions, resources and permissions;
- approval path and whether it is independent of the agent;
- data/exposure sources and freshness;
- collector identity, timestamp and configuration fingerprint.

The user must be able to distinguish:
- **Authenticated runtime assessment** — gathered from an approved platform adapter.
- **Signed configuration import** — supplied and verified as a signed export.
- **Static source review** — based on public or supplied source code, not live state.
- **Unverified manual snapshot** — useful for triage, but not proof.

## First financial-services control pack

The first control pack focuses on agents with payment, account servicing, treasury or other financially consequential actions.

Initial controls:
- the mandate exists, is current and covers the requested action;
- enabled tools do not exceed the approved tool/action scope;
- resource access is restricted to the smallest required account/customer/supplier scope;
- high-consequence writes cannot be confirmed by the agent itself;
- approvals are separate from the model turn loop and agent process;
- transaction, daily and shared exposure limits are explicit;
- approval and decision evidence can be reconstructed and independently verified;
- audit records have a defined integrity and retention approach;
- source evidence is authenticated and sufficiently fresh.

## First connector targets

Build adapters only after confirming access and vendor capability:
- MCP tool/catalog inspection (read-only);
- LangGraph / LangChain tool and graph inspection;
- Microsoft Copilot Studio / Azure AI agent configuration;
- AWS Bedrock Agents;
- Google Vertex AI Agent Builder;
- OpenAI Agents SDK deployments and tool definitions;
- internal bank orchestration platforms.

A connector must never assume that a source-code tool list is the same as deployed permissions. It must read the effective deployed configuration or identify that it cannot.

## Acceptance criteria for the pilot

A pilot is ready for a controlled institutional evaluation when:
- at least one approved platform adapter retrieves a deployed agent's effective configuration;
- the adapter identifies the correct tenant, environment and deployed instance;
- Auctor can compare the live snapshot with an approved mandate;
- the engine identifies an intentionally over-broad tool, an expired/revoked mandate and an action without an independent approval boundary;
- every finding has a clear correction and a verification test;
- an authorised operator can apply a correction through the source platform;
- a second snapshot proves the correction, and the original finding remains in the audit history;
- a configuration change after remediation causes a new assessment;
- negative, missing and stale evidence always remains HOLD / provisional, never a clean bill of health.

A clean result means only that no configured checks failed against the supplied evidence. It is not a guarantee that the agent is safe or compliant.


## Manual snapshot assessment

The current UI accepts an Auctor JSON snapshot export. See the example at examples/agent-snapshot.example.json.

The endpoint POST /api/v1/assurance/inspect validates the snapshot and evaluates it without persisting the submitted configuration. It forcibly sets collector_authenticated=false, even when the uploaded JSON claims otherwise. This prevents a customer-supplied file from self-certifying its provenance.

Manual assessment is useful for triage and connector development. It cannot prove that the exported settings are the effective permissions of a running agent. Auctor must retain provisional status until an approved server-side connector authenticates to the platform, reads the deployed instance and verifies its evidence.
