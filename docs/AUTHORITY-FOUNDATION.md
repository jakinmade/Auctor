# Authority Foundation v1

## Purpose

This release defines immutable, versioned domain records for delegated authority. It is a foundation layer only. It does not authenticate identities, persist passports, enforce runtime actions, reserve shared exposure or execute agent actions.

## Components

- `authority.py`: validated models for Authority Passport, delegation links, evidence references, policy packs, control definitions and decision provenance.
- `canonical_fingerprint`: deterministic SHA-256 fingerprinting for immutable records. Set-valued scopes are normalised before hashing; ordered delegation and evidence sequences retain their order.
- `tests/test_authority.py`: validation, lifecycle, delegation-chain, policy-version, provenance and fingerprint tests.

## Invariants

1. Passport and policy records are immutable and reject unknown fields.
2. Passport versions are positive and each passport is bound to a tenant, principal, agent, platform and environment.
3. Every passport version after the initial version must reference the immediately preceding passport version and its SHA-256 fingerprint.
4. The delegation chain starts at the principal, has continuous parent and identity references, and ends at the agent.
5. Delegation issuer and approver are distinct; an optional reviewer is distinct from both.
6. Timestamps must be timezone-aware and validity windows must be ordered.
7. Quantity limits and units are supplied together.
8. Delegation and evidence identifiers are unique within a passport.
9. Expiry and not-yet-valid states are derived without mutating the issued record.
10. A policy pack contains one explicit version of each stable control ID; later policy versions reference the immediately preceding version fingerprint.
11. Decision provenance binds passport and policy versions and fingerprints, control-pack, adapter, engine and receipt-schema versions, plus evidence digests.

## Trust boundaries

- A digest proves consistency against the digest value, not source authenticity or truth.
- A structurally valid delegation chain does not prove the named parties had authority to delegate or approve.
- No identity provider, signing authority, tenant authorisation middleware or revocation feed is integrated here.
- The module does not reserve exposure, block agents, call tools, move money or settle transactions.
- These models are not a runtime authorisation gateway until identity binding, persistence, revocation, policy activation and transactional enforcement are implemented and independently tested.

## Compatibility

This is an additive domain layer. Existing decision engine, API routes, database schema, browser assets and SEAL v1 receipt format remain unchanged. The new models are not yet wired into live assessment endpoints or receipts; that integration is a separately gated release.
