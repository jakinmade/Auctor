# Auctor agent assessment input profile

## Purpose

This document defines the minimum evidence Auctor currently uses for its browser-local agent authority assessment. It is an Auctor input profile, not a claim that a single industry-wide agent configuration export schema exists.

Vendor export formats vary. The browser minimiser reads a limited set of recognised fields, maps them into Auctor's de-identified assessment contract, and drops unknown or unnecessary fields. Missing values must remain unknown; they must not be inferred.

## Fields used by the current assessment

| Evidence area | Recognised information | Why it matters |
|---|---|---|
| Operating context | Environment and agent status | Establishes where the agent is operating and whether it is active |
| Accountability | Whether an accountable owner is present | Supports clear assignment of responsibility |
| Mandate | Status, expiry and approved actions | Establishes the stated boundary of delegated authority |
| Capabilities | Tools/capabilities and action types | Identifies what the agent can invoke |
| Access | Read, write, admin or unknown | Helps identify excessive functionality and privilege |
| Scope | Narrow, broad or unknown resource scope | Helps assess how widely an action can affect resources |
| Human control | Whether approval is required and approval mode | Identifies whether consequential actions have a human or independent approval gate |
| Auditability | Whether audit signing is enabled | Indicates whether an audit integrity control is present |

The browser minimiser also counts excluded or generalised identity, personal, credential, network, free-text and unknown fields. Those source values are not part of the server-side assessment contract.

## Do not submit

Do not include passwords, API keys, bearer tokens, private keys, customer or employee records, personal contact details, private system prompts, free-text notes, endpoint URLs, IP addresses, or raw resource/account identifiers. These are not required by the current assessment contract.

## Standards and control rationale

Auctor's current profile is informed by, but does not claim certification against, the following public frameworks:

- **NIST AI Risk Management Framework 1.0**: GOVERN includes AI system inventory, defined roles and responsibilities, and ongoing monitoring. MAP, MEASURE and MANAGE structure the lifecycle risk process. NIST expressly describes its functions as outcomes and actions, not a prescriptive checklist.
- **OWASP Top 10 for LLM Applications**: the Excessive Agency risk identifies excessive functionality, excessive permissions and excessive autonomy as common root causes. This directly supports collecting tool/action, access, scope and approval evidence.
- **ISO/IEC 42001:2023**: establishes an AI management system framework, including assigned responsibilities and risk planning. It is an organisational management-system standard, not an agent configuration file format.

There is no single universal, vendor-neutral agent export schema established by these sources. Auctor therefore defines a narrow, transparent input profile aligned to the control questions above rather than presenting a proprietary list as an industry standard.

## Current limitation

A manual JSON export is not authenticated proof of a live agent configuration. The current assessment does not verify the collector, runtime state or authenticity of the export. Auctor must label absent evidence as unknown and must not claim runtime assurance until trusted, read-only connectors and provenance checks are implemented.

## References

- NIST AI RMF 1.0: https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.100-1.pdf
- NIST AI RMF GOVERN Playbook: https://airc.nist.gov/airmf-resources/playbook/govern/
- OWASP LLM06:2025 Excessive Agency: https://genai.owasp.org/download/43299/
- OWASP GenAI Security Project, LLM03:2026 Excessive Agency: https://genai.owasp.org/llm2026/llm032026-excessive-agency/
- ISO/IEC 42001 overview: https://www.iso.org/insights/iso-42001-explained
