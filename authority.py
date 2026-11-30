"""Immutable, versioned authority domain models for Auctor.

Validation and fingerprinting only. No identity authentication, persistence,
runtime enforcement, reservation, or external action execution is performed.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from hashlib import sha256
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class EvidenceReference(Record):
    evidence_id: str = Field(min_length=1, max_length=120)
    evidence_type: str = Field(min_length=1, max_length=80)
    source: str = Field(min_length=1, max_length=160)
    digest_sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")
    captured_at: datetime
    valid_until: datetime | None = None
    verification_status: Literal["UNVERIFIED", "VERIFIED", "REJECTED"] = "UNVERIFIED"

    @field_validator("captured_at", "valid_until")
    @classmethod
    def aware(cls, value):
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("timestamps must include a valid timezone")
        return value

    @model_validator(mode="after")
    def validity(self):
        if self.valid_until is not None and self.valid_until <= self.captured_at:
            raise ValueError("evidence valid_until must be after captured_at")
        return self


class DelegationLink(Record):
    delegation_id: str = Field(min_length=1, max_length=120)
    delegator_id: str = Field(min_length=1, max_length=120)
    delegate_id: str = Field(min_length=1, max_length=120)
    issuer_id: str = Field(min_length=1, max_length=120)
    approver_id: str = Field(min_length=1, max_length=120)
    reviewer_id: str | None = Field(default=None, min_length=1, max_length=120)
    parent_delegation_id: str | None = Field(default=None, min_length=1, max_length=120)
    issued_at: datetime
    valid_from: datetime
    valid_until: datetime | None = None

    @field_validator("issued_at", "valid_from", "valid_until")
    @classmethod
    def aware(cls, value):
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("timestamps must include a valid timezone")
        return value

    @model_validator(mode="after")
    def delegation_rules(self):
        if self.delegator_id == self.delegate_id:
            raise ValueError("self-delegation is not permitted")
        if self.issuer_id == self.approver_id:
            raise ValueError("delegation issuer and approver must be independent")
        if self.reviewer_id in {self.issuer_id, self.approver_id}:
            raise ValueError("reviewer must be independent of issuer and approver")
        if self.valid_until is not None and self.valid_until <= self.valid_from:
            raise ValueError("delegation valid_until must be after valid_from")
        return self


class AuthorityPassport(Record):
    passport_id: str = Field(min_length=1, max_length=120)
    version: int = Field(ge=1)
    status: Literal["DRAFT", "ACTIVE", "SUSPENDED", "REVOKED", "SUPERSEDED"]
    tenant_id: str = Field(min_length=1, max_length=120)
    principal_id: str = Field(min_length=1, max_length=120)
    agent_id: str = Field(min_length=1, max_length=120)
    platform: str = Field(min_length=1, max_length=100)
    environment: Literal["production", "staging", "sandbox", "development"]
    delegation_chain: tuple[DelegationLink, ...] = Field(min_length=1, max_length=32)
    allowed_actions: frozenset[str] = Field(min_length=1, max_length=200)
    allowed_resources: frozenset[str] = Field(min_length=1, max_length=200)
    allowed_tools: frozenset[str] = Field(default_factory=frozenset, max_length=200)
    max_action_quantity: int | None = Field(default=None, ge=1)
    max_action_unit: str | None = Field(default=None, min_length=1, max_length=32)
    valid_from: datetime
    valid_until: datetime | None = None
    issued_at: datetime
    evidence: tuple[EvidenceReference, ...] = Field(default_factory=tuple, max_length=100)
    supersedes_passport_id: str | None = Field(default=None, min_length=1, max_length=120)
    supersedes_passport_version: int | None = Field(default=None, ge=1)
    supersedes_fingerprint_sha256: str | None = Field(default=None, pattern=r"^[a-fA-F0-9]{64}$")
    change_reason: str = Field(min_length=1, max_length=500)

    @field_validator("valid_from", "valid_until", "issued_at")
    @classmethod
    def aware(cls, value):
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("timestamps must include a valid timezone")
        return value

    @field_validator("allowed_actions", "allowed_resources", "allowed_tools")
    @classmethod
    def nonblank_scopes(cls, values):
        if any(not value.strip() for value in values):
            raise ValueError("scope entries must not be blank")
        return values

    @model_validator(mode="after")
    def passport_rules(self):
        if self.valid_until is not None and self.valid_until <= self.valid_from:
            raise ValueError("passport valid_until must be after valid_from")
        if (self.max_action_quantity is None) != (self.max_action_unit is None):
            raise ValueError("quantity limit and unit must be supplied together")
        if self.max_action_unit is not None and not self.max_action_unit.strip():
            raise ValueError("max_action_unit must not be blank")
        lineage = (self.supersedes_passport_id, self.supersedes_passport_version, self.supersedes_fingerprint_sha256)
        if self.version == 1 and any(value is not None for value in lineage):
            raise ValueError("initial passport version must not have supersession fields")
        if self.version > 1 and any(value is None for value in lineage):
            raise ValueError("later passport versions must reference the prior passport and fingerprint")
        if self.supersedes_passport_version is not None and self.supersedes_passport_version != self.version - 1:
            raise ValueError("passport must supersede the immediately preceding version")
        if self.supersedes_passport_id == self.passport_id:
            raise ValueError("a passport cannot supersede itself")
        links = self.delegation_chain
        ids = [link.delegation_id for link in links]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate delegation IDs")
        if links[0].parent_delegation_id is not None:
            raise ValueError("root delegation must not reference a parent")
        if links[0].delegator_id != self.principal_id:
            raise ValueError("passport principal must be the root delegator")
        for previous, current in zip(links, links[1:]):
            if current.parent_delegation_id != previous.delegation_id:
                raise ValueError("delegation parent references are not continuous")
            if previous.delegate_id != current.delegator_id:
                raise ValueError("delegation identities are not continuous")
        if links[-1].delegate_id != self.agent_id:
            raise ValueError("final delegation recipient must be the agent")
        evidence_ids = [item.evidence_id for item in self.evidence]
        if len(evidence_ids) != len(set(evidence_ids)):
            raise ValueError("duplicate evidence IDs")
        return self

    def state_at(self, at: datetime | None = None) -> str:
        """Derive effective time state without mutating the issued record."""
        at = at or datetime.now(timezone.utc)
        if at.tzinfo is None or at.utcoffset() is None:
            raise ValueError("evaluation time must include a valid timezone")
        if self.status != "ACTIVE":
            return self.status
        if at < self.valid_from:
            return "NOT_YET_VALID"
        if self.valid_until is not None and at >= self.valid_until:
            return "EXPIRED"
        for link in self.delegation_chain:
            if at < link.valid_from:
                return "NOT_YET_VALID"
            if link.valid_until is not None and at >= link.valid_until:
                return "EXPIRED"
        return "ACTIVE"


class ControlDefinition(Record):
    control_id: str = Field(pattern=r"^[A-Z][A-Z0-9_]{2,79}$")
    version: int = Field(ge=1)
    objective: str = Field(min_length=1, max_length=500)
    applicability: tuple[str, ...] = Field(min_length=1, max_length=50)
    required_evidence: tuple[str, ...] = Field(default_factory=tuple, max_length=50)
    evaluation_method: str = Field(min_length=1, max_length=500)
    outcomes: tuple[Literal["PASS", "FAIL", "INDETERMINATE", "NOT_APPLICABLE"], ...] = Field(min_length=2, max_length=4)
    decision_effect: Literal["ALLOW", "HOLD", "DENY", "FINDING_ONLY"]
    mappings: tuple[str, ...] = Field(default_factory=tuple, max_length=50)

    @model_validator(mode="after")
    def unique_outcomes(self):
        if len(self.outcomes) != len(set(self.outcomes)):
            raise ValueError("control outcomes must be unique")
        return self


class PolicyPack(Record):
    policy_id: str = Field(min_length=1, max_length=120)
    version: int = Field(ge=1)
    status: Literal["DRAFT", "ACTIVE", "RETIRED"]
    effective_from: datetime
    effective_until: datetime | None = None
    supersedes_version: int | None = Field(default=None, ge=1)
    supersedes_fingerprint_sha256: str | None = Field(default=None, pattern=r"^[a-fA-F0-9]{64}$")
    controls: tuple[ControlDefinition, ...] = Field(min_length=1, max_length=500)

    @field_validator("effective_from", "effective_until")
    @classmethod
    def aware(cls, value):
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("timestamps must include a valid timezone")
        return value

    @model_validator(mode="after")
    def policy_rules(self):
        if self.effective_until is not None and self.effective_until <= self.effective_from:
            raise ValueError("policy effective_until must be after effective_from")
        if self.version == 1 and (self.supersedes_version is not None or self.supersedes_fingerprint_sha256 is not None):
            raise ValueError("initial policy version must not have supersession fields")
        if self.version > 1 and (self.supersedes_version is None or self.supersedes_fingerprint_sha256 is None):
            raise ValueError("later policy versions must reference the prior version fingerprint")
        if self.supersedes_version is not None and self.supersedes_version != self.version - 1:
            raise ValueError("policy must supersede the immediately preceding version")
        ids = [item.control_id for item in self.controls]
        if len(ids) != len(set(ids)):
            raise ValueError("policy pack must contain one version of each control ID")
        return self


class DecisionProvenance(Record):
    decision_id: str = Field(min_length=1, max_length=120)
    evaluated_at: datetime
    principal_id: str = Field(min_length=1, max_length=120)
    agent_id: str = Field(min_length=1, max_length=120)
    passport_id: str = Field(min_length=1, max_length=120)
    passport_version: int = Field(ge=1)
    passport_fingerprint_sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")
    policy_id: str = Field(min_length=1, max_length=120)
    policy_version: int = Field(ge=1)
    policy_fingerprint_sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")
    control_pack_version: str = Field(min_length=1, max_length=80)
    adapter_version: str = Field(min_length=1, max_length=80)
    decision_engine_version: str = Field(min_length=1, max_length=80)
    receipt_schema_version: str = Field(min_length=1, max_length=80)
    evidence_digests: tuple[str, ...] = Field(default_factory=tuple, max_length=100)

    @field_validator("evaluated_at")
    @classmethod
    def aware(cls, value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("decision timestamp must include a valid timezone")
        return value

    @field_validator("evidence_digests")
    @classmethod
    def valid_digests(cls, values):
        if any(len(value) != 64 or any(ch not in "0123456789abcdefABCDEF" for ch in value) for value in values):
            raise ValueError("evidence digests must be SHA-256 hexadecimal strings")
        return tuple(value.lower() for value in values)


def _canonical(value):
    if isinstance(value, BaseModel):
        return _canonical(value.model_dump(mode="python"))
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("cannot fingerprint a naive datetime")
        return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
    if isinstance(value, dict):
        return {str(k): _canonical(v) for k, v in sorted(value.items(), key=lambda item: str(item[0]))}
    if isinstance(value, (set, frozenset)):
        items = [_canonical(item) for item in value]
        return sorted(items, key=lambda item: json.dumps(item, sort_keys=True, separators=(",", ":")))
    if isinstance(value, (tuple, list)):
        return [_canonical(item) for item in value]
    return value.value if hasattr(value, "value") else value


def canonical_fingerprint(model: BaseModel) -> str:
    """Stable SHA-256 fingerprint; set order is normalised, sequence order retained."""
    payload = _canonical(model)
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return sha256(raw.encode("utf-8")).hexdigest()
