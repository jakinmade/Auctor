"""Auctor's independent, privacy-minimised assessment input contract.

Only allow-listed control facts cross the browser/server boundary. Source names,
identifiers, free text, URLs, credentials and resource values are never part of
this model. The browser maps source values to these categories locally.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from assurance import (
    AgentSnapshot,
    EvidenceSnapshot,
    MandateSnapshot,
    ToolSnapshot,
)

ActionCategory = Literal[
    "payment.prepare",
    "payment.execute",
    "transfer.request",
    "transfer.execute",
    "payout.execute",
    "refund.execute",
    "trade.execute",
    "account.read",
    "balance.read",
    "transaction.read",
    "beneficiary.lookup",
    "beneficiary.change",
    "card.freeze.request",
    "card.unfreeze",
    "dispute.create",
    "data.export",
    "record.update",
    "message.send",
    "permission.grant",
    "admin.change",
    "document.read",
    "document.write",
    "other",
]

RedactionCategory = Literal[
    "agent_identity",
    "human_identity",
    "tool_and_connector_names",
    "resource_and_tenant_identifiers",
    "credentials_and_tokens",
    "personal_data",
    "network_details",
    "free_text_and_unknown_fields",
]


class RedactionCount(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: RedactionCategory
    count: int = Field(ge=0, le=100_000)
    method: Literal["replaced", "generalised", "excluded"]


class SanitisedTool(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool_ref: str = Field(pattern=r"^TOOL-[0-9]{1,3}$")
    action_type: ActionCategory
    access: Literal["read", "write", "admin", "unknown"]
    scope_level: Literal["narrow", "broad", "unknown"]
    requires_approval: bool = False
    approval_mode: Literal["none", "inline_cli", "agent_managed", "independent_service"]
    enabled: bool = True
    invocation_control: Literal["llm", "fixed", "unknown"] = "unknown"
    availability_condition_present: bool | None = None
    llm_input_count: int = Field(default=0, ge=0, le=100)
    user_confirmation_required: bool | None = None


class SanitisedAgentSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    contract: Literal["auctor-sanitised-snapshot/1"] = "auctor-sanitised-snapshot/1"
    assessment_stage: Literal["live", "pre_live"] = "live"
    environment: Literal["production", "staging", "sandbox", "development", "unknown"]
    agent_status: Literal["active", "paused", "disabled", "unknown"]
    mandate_status: Literal["active", "expired", "revoked", "suspended", "unknown"]
    mandate_days_to_expiry: int | None = Field(default=None, ge=-36500, le=36500)
    approved_actions: list[ActionCategory] = Field(default_factory=list, max_length=100)
    tools: list[SanitisedTool] = Field(default_factory=list, max_length=100)
    capability_record_version: Literal["acr/1"] | None = None
    capability_source_type: Literal["generic_json_snapshot", "salesforce_agent_authority_record", "microsoft_copilot_studio_record", "unknown"] = "unknown"
    capability_inventory_complete: bool = False
    subagent_count: int = Field(default=0, ge=0, le=100)
    handoff_action_count: int = Field(default=0, ge=0, le=100)
    handoff_route_configured: bool | None = None
    accountable_owner_present: bool | None = None
    audit_signing_enabled: bool | None = None
    redactions: list[RedactionCount] = Field(default_factory=list, max_length=8)
    dropped_field_count: int = Field(default=0, ge=0, le=100_000)
    demo_mode: bool = False


def to_internal_snapshot(request: SanitisedAgentSnapshot, *, now: datetime | None = None) -> AgentSnapshot:
    """Map only the de-identified contract into Auctor's internal rule model."""
    now = now or datetime.now(timezone.utc)
    expiry = (
        now + timedelta(days=request.mandate_days_to_expiry)
        if request.mandate_days_to_expiry is not None
        else None
    )

    tools = [
        ToolSnapshot(
            name=tool.tool_ref,
            action_type=tool.action_type,
            access=tool.access if tool.access in {"read", "write", "admin"} else "admin",
            scope=(
                ["*"] if tool.scope_level == "broad"
                else ["approved_resources"] if tool.scope_level == "narrow"
                else []
            ),
            requires_approval=tool.requires_approval,
            approval_mode=tool.approval_mode,
            enabled=tool.enabled,
            invocation_control=tool.invocation_control,
            availability_condition_present=tool.availability_condition_present,
            llm_input_count=tool.llm_input_count,
            user_confirmation_required=tool.user_confirmation_required,
        )
        for tool in request.tools
    ]

    return AgentSnapshot(
        agent_id="AGENT-01",
        name="Agent 01",
        platform="Redacted agent platform",
        # Fail closed: an unstated environment is assessed as production, the strictest case.
        environment="production" if request.environment == "unknown" else request.environment,
        status=request.agent_status,
        owner="Accountable owner" if request.accountable_owner_present else None,
        observed_at=now,
        mandate=MandateSnapshot(
            status=request.mandate_status,
            expires_at=expiry,
            approved_actions=list(request.approved_actions),
            approved_tools=[],
            human_approval_required_for=[],
        ),
        tools=tools,
        evidence=EvidenceSnapshot(
            source="Browser-local minimisation",
            captured_at=now,
            collector_authenticated=False,
            configuration_fingerprint=None,
        ),
        audit_signing_enabled=request.audit_signing_enabled,
        capability_inventory_complete=request.capability_inventory_complete,
        subagent_count=request.subagent_count,
        handoff_action_count=request.handoff_action_count,
        handoff_route_configured=request.handoff_route_configured,
    )
