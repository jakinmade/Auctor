# Auctor SEAL

## Purpose

SEAL is Auctor's portable evidence receipt for a de-identified agent assessment. It records what control categories were submitted, what the engine found, which corrections were recommended, what the browser reports having removed, and what evidence limitations remain.

SEAL is independent Auctor functionality. It does not import, call or depend on Neverheld.

## The user-facing promise

**The source configuration stays with the user. Auctor returns the evidence.**

A receipt must never contain the original agent configuration, agent name, owner name, tool names, connector names, tenant identifiers, customer/account/resource identifiers, credentials, personal details, network addresses or free text.

## Receipt contents

`auctor-seal/1` contains:

- a unique receipt ID, issuer and issue time;
- a neutral subject reference (`AGENT-01`) and coarse environment/status fields;
- the assessment basis and provisional status;
- deterministic findings with rule IDs, severity, plain-English explanation, potential impact, correction and revalidation step;
- positive controls recognised by the engine;
- browser-generated redaction categories and counts;
- the fixed list of control categories received by Auctor;
- an explicit statement that the original file was not transmitted to the application endpoint;
- an explicit application retention statement;
- an evidence and limitation statement;
- SHA-256 hash over the canonical receipt body;
- Ed25519 signature status, key ID, signature and public key when signing is configured.

## Signing

The service reads a dedicated Ed25519 private seed from the Railway/runtime secret:

- `AUCTOR_SEAL_PRIVATE_KEY_B64`: base64-encoded 32-byte Ed25519 private seed;
- `AUCTOR_SEAL_KEY_ID`: identifier for the active signing key.

The private seed must never be committed to GitHub, placed in the frontend, returned from any API or reused from another product. The public key is returned by `GET /api/v1/seal/public-key` and is included in signed receipts for convenience.

A public key included in a receipt is not, by itself, proof that the key belongs to Auctor. A relying party must compare it with a trusted Auctor key obtained through an authenticated, separately trusted channel. Key rotation must retain old public keys for verification of previously issued receipts.

When no signing key is configured, the service issues a hash-only demonstration receipt with `signature.status = NOT_CONFIGURED`. This must never be described as a signed attestation or gold-standard release. The UI labels it accordingly.

## Verification

- `POST /api/v1/seal/verify` checks the body hash and Ed25519 signature.
- `GET /api/v1/seal/public-key` returns the public key and key ID.
- `python verify_seal.py receipt.json trusted-public-key.json` verifies a downloaded receipt offline.

The command-line verifier requires a trusted public key file. Do not blindly trust a key copied only from the receipt being verified.

## Trust levels

Keep these claims separate:

1. **Hash integrity:** the receipt body matches its SHA-256 digest.
2. **Issuer signature:** the receipt signature verifies against a trusted Auctor Ed25519 public key.
3. **Collection authenticity:** not established by a manual browser import.
4. **Runtime authenticity:** not established until an authenticated platform connector captures the effective deployed configuration.
5. **Independent timestamp:** not currently provided by SEAL/1.
6. **Session attestation:** not currently provided by SEAL/1.

A signed receipt proves that the Auctor signing key signed the assessment record. It does not make a self-supplied configuration export into authenticated runtime evidence.

## Verification test cases

The test suite must demonstrate:
- signed receipts verify against the trusted public key;
- altered receipt content fails hash/signature verification;
- missing or malformed key material does not produce a signed status;
- sensitive source identities are not present in the receipt body;
- a hash-only receipt is clearly marked unsigned;
- a receipt can be verified after download without access to the original agent export.

## Assessment digest (reproducibility)

Each receipt carries `body.reproducibility.assessment_digest`: a SHA-256 fingerprint over the receipt format, the assessment rules version (`auctor-assurance-rules/1`), the subject and the full assessment (status, findings and positive controls). It deliberately excludes the receipt ID, issue time, privacy summary and evidence notes.

The same de-identified facts assessed under the same rules version always produce the same digest, so a reviewer can re-run an assessment and compare digests. A different digest means the facts, the findings or the rules version changed. The digest sits inside the hashed and signed body. The verifier recomputes it and reports `assessment_digest_valid`; receipts issued before this field existed report `None` and still verify.

The rules version must be bumped whenever an assessment rule, wording or threshold changes.
