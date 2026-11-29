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

## Evidence model and privacy boundary

The user must be able to distinguish:
- **Authenticated runtime assessment** — gathered by an approved platform adapter whose identity is verified server-side.
- **Signed configuration import** — supplied and verified as a signed export, but not necessarily the effective deployed state.
- **Static source review** — based on public or supplied source code, not live state.
- **Browser-local manual import** — the source file is inspected in the user's browser and reduced to the de-identified Auctor contract. Useful for triage, but not proof of live state.

The original source export is never submitted to the SEAL endpoint. In the manual path, Auctor receives only:
- coarse environment, agent status and mandate status;
- days to mandate expiry, not an exact expiry timestamp;
- fixed action categories;
- neutral tool references and action categories;
- access and approval categories;
- narrow/broad/unknown resource scope;
- owner-present and audit-signing flags;
- browser-generated redaction counts.

The user's view may show the original agent details locally, but Auctor's assessment service does not need or receive them. The engine must not retain source files, identities, credentials, resource identifiers or free text.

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


## Browser-local import and SEAL

The current UI accepts a JSON configuration export and minimises it in the browser. It replaces agent identity with AGENT-01, tool names with neutral tool references, generalises resource scopes and excludes credentials, personal information, network details, free text and unknown fields.

The user sees the redaction categories and counts before choosing to submit. The frontend sends only the strict de-identified contract to POST /api/v1/seal/assess. The raw export endpoint has been removed. The API rejects additional fields and does not write the assessment or SEAL receipt to the database.

The returned SEAL JSON contains findings, positive controls, the browser-generated redaction summary, privacy statements, evidence limitations, a SHA-256 hash and an Ed25519 signature when a dedicated key is configured. Without the key, the receipt is explicitly marked hash-only and must not be described as a signed attestation.

The browser-generated redaction tally is not independent proof that the published minimiser ran. A live assessment still requires an authenticated, read-only platform adapter and a fresh configuration fingerprint. See docs/PRIVACY-BOUNDARY.md and docs/SEAL.md.

