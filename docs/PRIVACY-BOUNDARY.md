# Auctor Privacy Boundary

## Purpose

Auctor should assess the authority and behaviour of an existing agent without becoming a store of the source configuration or the sensitive business data around it.

The default manual assessment path is therefore **browser-local minimisation**. The original configuration is selected and read in the user's browser. The browser maps it to a small, allow-listed control contract. Only that contract reaches the Auctor assessment service.

## Data flow

1. The user selects a JSON configuration export.
2. Browser code reads the export locally.
3. The browser replaces direct agent identity with `AGENT-01`.
4. Tool and connector names are replaced with `TOOL-001`, `TOOL-002`, and so on.
5. Resource and tenant identifiers are reduced to `narrow`, `broad` or `unknown`.
6. Credentials, tokens, personal information, network addresses, URLs, free text and unrecognised fields are excluded.
7. The user sees the redaction categories and counts before choosing to submit.
8. Only the strict `auctor-sanitised-snapshot/1` contract is sent to `POST /api/v1/seal/assess`.
9. Auctor evaluates the reduced facts in memory and returns a `auctor-seal/1` JSON receipt.
10. The UI clears its retained sanitised input after the response. The user downloads the receipt.

## Fields allowed through

The server accepts only these categories:
- environment category;
- operating status;
- mandate status and days to expiry, not an exact expiry timestamp;
- approved action categories from a fixed enumeration;
- neutral tool references, action categories, access levels and approval modes;
- resource scope category, never the resource names or identifiers;
- whether an accountable owner exists, not the owner's identity;
- whether audit signing is enabled;
- browser-generated redaction counts and a count of dropped fields.

The request schema rejects additional fields. The SEAL endpoint does not accept the source agent ID, name, platform name, tool names, connector names, URLs, credentials, personal data or the original scope values.

## Application handling

The SEAL assessment endpoint:
- caps the request body size;
- validates the strict de-identified schema;
- returns generic validation errors without echoing the submitted value;
- sets `Cache-Control: no-store, private` and `Pragma: no-cache`;
- does not write the request, assessment or SEAL receipt to SQLite;
- does not write the request body to application logs, files or task queues;
- returns the receipt directly to the caller.

The existing SQLite decision history belongs only to the synthetic financial simulation. It is not used by the private SEAL assessment path.

**Deployment caveat:** application-level non-persistence is not the same as a claim that no infrastructure provider ever sees request metadata. Railway and any future hosting, proxy, monitoring or support layer have their own operational metadata and retention settings. Before a regulated production pilot, those settings, access controls and contractual terms must be reviewed. The application must never log request bodies.

## What the user sees

Before submission, the UI shows each redaction category, the browser's count, and whether fields were replaced, generalised or excluded. It shows the boundary clearly:

- Original export: remains in the user's browser.
- De-identified controls: sent to Auctor.
- SEAL: returned to the user as JSON.

The tally is browser-generated. It is useful transparency, but it is not independently attested proof that a browser ran the published minimiser. A later platform connector must authenticate its own collection and issue connector-backed evidence.

## What Auctor does not claim

The manual path does not prove:
- the export is complete;
- the export came from the real agent or its live platform;
- the reviewed settings are the effective deployed permissions;
- the collection process was authenticated;
- the agent has been changed or repaired;
- an agent is safe or compliant.

This boundary is deliberately honest. The next assurance step is a read-only, authenticated platform adapter whose collector identity and evidence provenance are established server-side.

## Privacy acceptance tests

The build must test that:
- the SEAL endpoint accepts the minimised contract;
- unknown and raw source fields are rejected;
- validation errors do not echo supplied sensitive values;
- the receipt contains neutral references and control categories only;
- no SEAL request is written to the decision database;
- returned SEAL responses are marked no-store;
- the receipt hash and signature fail verification after any body alteration.
