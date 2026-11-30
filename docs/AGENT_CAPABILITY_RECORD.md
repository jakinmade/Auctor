# Agent Capability Record (ACR) v1

## Purpose

The Agent Capability Record establishes an inventory of what an agent configuration declares it can do. Auctor then compares those capability facts with the mandate and existing assurance controls.

The sequence is Discover declared agents, subagents and executable actions; describe how actions are selected, conditioned and confirmed; reconcile capabilities against delegated authority; and evidence findings and revalidation in the existing Auctor SEAL workflow.

## Current implementation boundary

The current browser importer accepts JSON snapshots. It maps allow-listed facts into the strict auctor-sanitised-snapshot/1 contract. Raw names, action targets, expressions, input names, prompts, identifiers, credentials and URLs must remain in the browser and are not sent to Auctor's API.

The ACR fields currently represented are action count and neutral tool references; action category and access/scope categories; LLM-selected, fixed-logic or unknown invocation control; presence or absence of an availability condition; count of LLM-populated inputs; user-confirmation requirement where explicitly represented; subagent count; human hand-off action count and route status where explicitly represented; and inventory completeness declaration.

Unknown values remain unknown. The importer must not infer that a missing field means a control is absent.

## Source support

Generic JSON snapshot is supported as a best-effort, user-supplied configuration snapshot. Its completeness and authenticity are not independently established.

Salesforce Agent Script (.agent) is not yet supported by the Auctor browser importer. AAR has a separate compiler-backed Salesforce parser using Salesforce's @sf-agentscript/agentforce compiler. That parser must be integrated as a separately tested adapter before Auctor claims native Agent Script support. A .agent file must not be treated as ordinary JSON.

## Assurance behaviour

The deterministic engine can flag LLM-selected actions explicitly recorded without an availability condition and human hand-off actions explicitly recorded without a configured route.

LLM-populated input counts and user-confirmation settings are recorded as observations, not treated as proof that the control is effective at runtime. These facts do not authenticate the source or prove that the reviewed export is the deployed configuration.

## Privacy and provenance

The original source remains browser-local. Only fixed, de-identified categories and counts cross the API boundary. The source file hash and raw target identifiers are not included in the ACR payload. A generic JSON import is not authenticated runtime evidence. SEAL signing proves integrity of the issued Auctor receipt, not authenticity or completeness of the source export.

## Next adapter

Integrate the existing AAR Salesforce parser as a browser-compatible, version-pinned adapter. It must fail closed on compiler errors, preserve the same ACR neutral contract, and have fixtures for successful compilation, rejected source, missing conditions, LLM-filled inputs, human escalation and outbound-route configuration.