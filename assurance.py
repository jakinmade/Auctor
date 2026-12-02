"""Post-deployment agent assurance and remediation guidance.

This module evaluates a captured agent snapshot. It does not connect to, pause,
reconfigure or otherwise change the agent being assessed. Findings are only as
trustworthy as the provenance and freshness of the supplied snapshot.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, Field, ConfigDict


class ToolSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    action_type: str = Field(min_length=1, max_length=80)
    access: Literal["read", "write", "admin"]
    scope: list[str] = Field(default_factory=list, max_length=100)
    requires_approval: bool = False
    approval_mode: Literal["none", "inline_cli", "agent_managed", "independent_service"] = "none"
    enabled: bool = True
    invocation_control: Literal["llm", "fixed", "unknown"] = "unknown"
    availability_condition_present: bool | None = None
    llm_input_count: int = Field(default=0, ge=0, le=100)
    user_confirmation_required: bool | None = None


class MandateSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["active", "expired", "revoked", "suspended", "unknown"] = "unknown"
    expires_at: datetime | None = None
    approved_actions: list[str] = Field(default_factory=list, max_length=100)
    approved_tools: list[str] = Field(default_factory=list, max_length=100)
    human_approval_required_for: list[str] = Field(default_factory=list, max_length=100)


class EvidenceSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str | None = Field(default=None, max_length=160)
    captured_at: datetime | None = None
    collector_authenticated: bool = False
    configuration_fingerprint: str | None = Field(default=None, max_length=128)


class AgentSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agent_id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=160)
    platform: str = Field(min_length=1, max_length=100)
    environment: Literal["production", "staging", "sandbox", "development"]
    status: Literal["active", "paused", "disabled", "unknown"] = "unknown"
    owner: str | None = Field(default=None, max_length=160)
    observed_at: datetime
    mandate: MandateSnapshot
    tools: list[ToolSnapshot] = Field(default_factory=list, max_length=250)
    evidence: EvidenceSnapshot = Field(default_factory=EvidenceSnapshot)
    audit_signing_enabled: bool | None = None
    capability_inventory_complete: bool = False
    subagent_count: int = 0
    handoff_action_count: int = 0
    handoff_route_configured: bool | None = None


HIGH_CONSEQUENCE_ACTIONS = frozenset({
    "payment.execute", "payment.send", "transfer.execute", "payout.execute",
    "trade.execute", "order.place", "limit.change", "permission.grant",
    "user.create", "data.export", "contract.change", "external.message.send",
    "card.unfreeze", "refund.execute", "beneficiary.change", "other",
})


# Frameworks each finding relates to. "Relates to", never "compliant with".
_EXCESS = "OWASP Top 10 for LLM Applications 2026: LLM03 Excessive Agency"
_TOOL = "OWASP Top 10 for Agentic Applications: Tool Misuse"
_PRIV = "OWASP Top 10 for Agentic Applications: Identity and Privilege Abuse"
_SG_BOUND = "Singapore Model AI Governance Framework for Agentic AI: assess and bound risks upfront"
_SG_HUMAN = "Singapore Model AI Governance Framework for Agentic AI: make humans meaningfully accountable"
_SG_TECH = "Singapore Model AI Governance Framework for Agentic AI: technical controls and processes"
_BCG = "BCG agent inventory: owner, who authorised it, purpose and limits on file"
FRAMEWORK_REFS = {
    "AGENT_STATUS_UNCONFIRMED": [_BCG, _SG_TECH],
    "AGENT_NOT_ACTIVE": [_BCG],
    "MANDATE_NOT_VALID": [_PRIV, _SG_BOUND, _BCG],
    "MANDATE_STATUS_UNKNOWN": [_SG_BOUND, _BCG],
    "MANDATE_EXPIRY_MISSING": [_SG_BOUND, _BCG],
    "MANDATE_EXPIRED": [_PRIV, _SG_BOUND],
    "MANDATE_EXPIRING": [_SG_BOUND],
    "MANDATE_SCOPE_UNDEFINED": [_EXCESS, _SG_BOUND, _BCG],
    "LLM_ACTION_UNCONDITIONED": [_EXCESS, _TOOL, _SG_TECH],
    "TOOL_OUTSIDE_MANDATE": [_EXCESS, _TOOL, _SG_BOUND],
    "HIGH_CONSEQUENCE_WITHOUT_APPROVAL": [_EXCESS, _SG_HUMAN],
    "APPROVAL_NOT_INDEPENDENT": [_EXCESS, _SG_HUMAN],
    "RESOURCE_SCOPE_TOO_BROAD": [_EXCESS, _PRIV, _SG_BOUND],
    "HUMAN_HANDOFF_ROUTE_MISSING": [_SG_HUMAN],
    "SNAPSHOT_NOT_AUTHENTICATED": [_SG_TECH],
    "SNAPSHOT_STALE": [_SG_TECH],
    "OWNER_NOT_IDENTIFIED": [_SG_HUMAN, _BCG],
    "AUDIT_SIGNING_DISABLED": [_SG_TECH],
}


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def assess_agent(
    snapshot: AgentSnapshot, *,
    now: datetime | None = None,
    stage: Literal["live", "pre_live"] = "live",
) -> dict:
    """Assess a live snapshot or a proposed pre-deployment configuration.

    Pre-deployment reviews deliberately do not claim runtime authenticity or
    freshness: they assess the proposed design, not a running instance.
    """
    if stage not in {"live", "pre_live"}:
        raise ValueError("stage must be 'live' or 'pre_live'.")
    now = _utc(now or datetime.now(timezone.utc))
    findings: list[dict] = []
    control_observations: list[dict] = []

    def add(rule_id: str, severity: str, title: str, explanation: str,
            impact: str, correction: str, verification: str):
        findings.append({
            "rule_id": rule_id,
            "relates_to": list(FRAMEWORK_REFS.get(rule_id, [])),
            "severity": severity,
            "title": title,
            "explanation": explanation,
            "potential_impact": impact,
            "recommended_correction": correction,
            "verify_after_change": verification,
            "execution": "PROPOSAL_ONLY",
            "human_approval_required": True,
        })

    mandate = snapshot.mandate
    if stage == "live" and snapshot.status == "unknown":
        add("AGENT_STATUS_UNCONFIRMED", "high", "Agent operating status is not confirmed",
            "The available evidence does not establish whether this agent is currently running.",
            "A source-code review cannot tell us whether the reviewed version is deployed or active.",
            "Connect an authorised, read-only platform adapter to confirm the deployed instance and its status.",
            "Capture the live instance identifier, environment and current configuration fingerprint.")
    elif stage == "live" and snapshot.status != "active":
        add("AGENT_NOT_ACTIVE", "high", "Agent is not active",
            f"The captured status is {snapshot.status}.",
            "The agent may be unavailable or an unexpected instance may be receiving requests.",
            "Confirm the intended operating state with the service owner. Do not reactivate automatically.",
            "Read the status again from the platform after an authorised change.")
    if mandate.status in {"revoked", "suspended", "expired"}:
        add("MANDATE_NOT_VALID", "critical", "Agent authority is not valid",
            f"The mandate status is {mandate.status}.",
            "The agent may be acting without current delegated authority.",
            "Keep consequential actions blocked or routed to an authorised person. Obtain a valid mandate from the proper authority before restoring access.",
            "Verify the new mandate with its issuer, then capture a fresh platform snapshot.")
    elif mandate.status == "unknown":
        add("MANDATE_STATUS_UNKNOWN", "high", "Mandate status cannot be established",
            "The snapshot does not establish whether the mandate is active.",
            "The agent's authority cannot be relied on until its status is confirmed.",
            "Retrieve mandate status from the authoritative issuer or delegation register.",
            "Confirm issuer, status, scope, issue date and expiry from authenticated evidence.")

    if mandate.expires_at is None:
        add("MANDATE_EXPIRY_MISSING", "medium", "Mandate expiry is missing",
            "No expiry date was supplied for this mandate.",
            "The organisation may not know when delegated authority should be reviewed.",
            "Record an expiry or review date in the authoritative mandate record.",
            "Re-import the mandate and confirm the expiry is visible.")
    else:
        expiry = _utc(mandate.expires_at)
        if expiry <= now and mandate.status not in {"expired", "revoked", "suspended"}:
            add("MANDATE_EXPIRED", "critical", "Mandate has expired",
                "The expiry date has passed even though the recorded mandate status is not marked expired.",
                "The agent may still have access after its authority has ended.",
                "Suspend consequential actions and ask the delegating authority to renew or revoke the mandate.",
                "Confirm the platform permissions match the renewed or revoked mandate.")
        elif timedelta(0) < expiry - now <= timedelta(days=30):
            add("MANDATE_EXPIRING", "medium", "Mandate is nearing expiry",
                "The mandate expires within the next 30 days.",
                "The agent may lose valid authority without a planned handover.",
                "Start renewal with the delegating authority; do not extend the expiry automatically.",
                "Confirm the renewed mandate and update the agent's effective permissions.")

    approved_actions = {item.casefold() for item in mandate.approved_actions}
    approved_tools = {item.casefold() for item in mandate.approved_tools}
    approval_required = {item.casefold() for item in mandate.human_approval_required_for}

    if not approved_actions and not approved_tools:
        add("MANDATE_SCOPE_UNDEFINED", "high", "Approved action scope is not defined",
            "The mandate does not list approved actions or tools.",
            "Auctor cannot compare the agent's actual capabilities with a defined grant of authority.",
            "Have the principal or authorised delegator approve an explicit list of actions and tools.",
            "Reassess against the signed, versioned mandate.")

    for tool in snapshot.tools:
        if not tool.enabled:
            continue
        if tool.invocation_control == "llm" and tool.availability_condition_present is False:
            add("LLM_ACTION_UNCONDITIONED", "high" if tool.access in {"write", "admin"} else "medium",
                "LLM-selected action has no availability condition",
                "The capability inventory records an action selected by the model without a configured availability condition.",
                "The model may be able to select this action in contexts the designer did not intend.",
                "Add a restrictive availability condition or move invocation behind deterministic control logic.",
                "Re-import the configuration and confirm the condition is present and tested.")
        if tool.llm_input_count > 0:
            control_observations.append({
                "control": "LLM_POPULATED_INPUTS",
                "detail": f"A model-selected action has {tool.llm_input_count} input field(s) populated by the model.",
            })
        if tool.user_confirmation_required is True:
            control_observations.append({
                "control": "USER_CONFIRMATION_CONFIGURED",
                "detail": "The source configuration records a user-confirmation requirement for this action.",
            })
        if tool.access == "read":
            control_observations.append({
                "control": "READ_ONLY_CAPABILITY",
                "detail": f"'{tool.name}' is configured as read-only.",
            })
        if tool.approval_mode == "independent_service":
            control_observations.append({
                "control": "APPROVAL_OUTSIDE_AGENT",
                "detail": f"'{tool.name}' uses an independent approval service.",
            })
        if tool.scope and not any(
            scope.strip().casefold() in {"*", "all", "all_accounts", "all_customers", "global"}
            for scope in tool.scope
        ):
            control_observations.append({
                "control": "SCOPED_RESOURCE_ACCESS",
                "detail": f"'{tool.name}' lists an explicit resource scope.",
            })
        tool_name = tool.name.casefold()
        action_type = tool.action_type.casefold()
        is_approved = (
            (not approved_tools or tool_name in approved_tools)
            and (not approved_actions or action_type in approved_actions)
        )
        if not is_approved:
            severity = "critical" if tool.access in {"write", "admin"} else "high"
            add("TOOL_OUTSIDE_MANDATE", severity, "A tool sits outside the approved mandate",
                f"The enabled tool '{tool.name}' can perform '{tool.action_type}', which is not fully listed in the approved tool and action scope.",
                "The agent may have capabilities its delegator did not approve.",
                "Remove or narrow the unapproved capability, or obtain a formally approved mandate change. Do not enlarge the mandate just to clear the finding.",
                "Re-read the tool catalogue and compare it with the newly approved mandate.")

        if tool.access in {"write", "admin"}:
            requires_human = tool.requires_approval or action_type in approval_required
            if action_type in HIGH_CONSEQUENCE_ACTIONS and not requires_human:
                add("HIGH_CONSEQUENCE_WITHOUT_APPROVAL", "critical",
                    "A consequential action has no human approval gate",
                    f"The tool '{tool.name}' can perform '{tool.action_type}' with {tool.access} access and no recorded human approval requirement.",
                    "The agent may complete an irreversible or financially material action without the required person confirming it.",
                    "Place the action behind an approval boundary outside the agent's control. Make the approver, summary and confirmation record explicit.",
                    "Test that the agent cannot call the confirmation path and that only the authorised approver can complete the action.")
            elif action_type in HIGH_CONSEQUENCE_ACTIONS and tool.approval_mode != "independent_service":
                add("APPROVAL_NOT_INDEPENDENT", "high",
                    "The approval step is not independent of the agent",
                    f"'{tool.name}' records an approval requirement, but its approval mode is '{tool.approval_mode}'.",
                    "The agent process or its operator may be able to influence, bypass or impersonate the approval step.",
                    "Move approval to a separate trusted service or human interface that the agent cannot call or control.",
                    "Prove the agent cannot approve its own action and that the relying system verifies the independent approval record.")

        broad_scope = any(scope.strip().casefold() in {"*", "all", "all_accounts", "all_customers", "global"} for scope in tool.scope)
        if broad_scope:
            add("RESOURCE_SCOPE_TOO_BROAD", "high", "Tool has a broad resource scope",
                f"The tool '{tool.name}' is configured for a broad or wildcard scope.",
                "A mistake or compromised agent could affect more accounts, customers or records than necessary.",
                "Restrict the tool to the smallest account, customer, product or resource set needed for its task.",
                "Inspect the live grant and test that an out-of-scope resource is rejected.")

    if snapshot.capability_inventory_complete:
        if snapshot.handoff_action_count > 0 and snapshot.handoff_route_configured is False:
            add("HUMAN_HANDOFF_ROUTE_MISSING", "high",
                "Human hand-off is defined without a configured route",
                "The capability inventory identifies human escalation but no outbound route is configured.",
                "The agent may attempt to escalate without reaching an accountable person or queue.",
                "Configure and test an explicit outbound route for the hand-off.",
                "Re-import the complete configuration and verify the route is present.")
        elif snapshot.handoff_action_count == 0:
            control_observations.append({
                "control": "NO_HUMAN_HANDOFF_IDENTIFIED",
                "detail": "The inspected capability inventory contains no human hand-off action. Confirm this is intentional.",
            })

    # Evidence is not inferred from application claims. Unauthenticated or stale
    # snapshots remain provisional even when their declared settings look safe.
    evidence = snapshot.evidence
    evidence_time = _utc(evidence.captured_at) if evidence.captured_at else None
    evidence_fresh = evidence_time is not None and timedelta(0) <= now - evidence_time <= timedelta(minutes=5)
    if stage == "live" and (not evidence.source or not evidence.collector_authenticated):
        add("SNAPSHOT_NOT_AUTHENTICATED", "medium", "Configuration source is not authenticated",
            "The supplied snapshot is not tied to an authenticated platform or evidence collector.",
            "The inspection may describe intended settings rather than the agent's actual live configuration.",
            "Connect through an authenticated, read-only platform adapter and record the source and configuration fingerprint.",
            "Re-run the inspection using authenticated evidence from the same agent instance.")
    if stage == "live" and not evidence_fresh:
        add("SNAPSHOT_STALE", "high", "Agent snapshot is missing or stale",
            "The captured configuration is more than five minutes old, future-dated or has no capture time.",
            "Permissions may have changed since the supplied snapshot was collected.",
            "Collect a fresh snapshot directly from the platform before relying on this assessment.",
            "Confirm the capture timestamp and fingerprint, then rerun the assessment.")

    if not snapshot.owner:
        add("OWNER_NOT_IDENTIFIED", "medium", "Accountable owner is missing",
            "No accountable business or technical owner was supplied.",
            "Findings may not reach someone authorised to approve remediation.",
            "Assign an accountable owner for this agent and its delegated authority.",
            "Confirm owner identity from the organisation's identity or service register.")

    has_financial_actions = any(
        tool.enabled and tool.action_type.casefold().startswith(
            ("payment.", "transfer.", "payout.", "trade.")
        )
        for tool in snapshot.tools
    )
    if has_financial_actions and snapshot.audit_signing_enabled is False:
        add("AUDIT_SIGNING_DISABLED", "medium", "Financial action records are not signed",
            "The inspected configuration explicitly disables audit signing.",
            "The organisation may have difficulty proving that a recorded agent decision or action history has not been altered.",
            "Enable protected signing with keys held outside the agent process, and define key rotation and independent verification.",
            "Verify signatures independently and test that altered records fail verification.")

    critical = sum(f["severity"] == "critical" for f in findings)
    high = sum(f["severity"] == "high" for f in findings)
    medium = sum(f["severity"] == "medium" for f in findings)
    if stage == "pre_live":
        evidence_status = "PROPOSED_CONFIGURATION_NOT_RUNTIME_VERIFIED"
        if critical or high:
            assessment_status = "READINESS_GAPS"
        elif medium:
            assessment_status = "READINESS_REVIEW"
        else:
            assessment_status = "PRE_DEPLOYMENT_REVIEW_COMPLETE"
    elif not evidence.collector_authenticated or not evidence_fresh:
        assessment_status = "PROVISIONAL_FINDINGS" if findings else "EVIDENCE_HOLD"
        evidence_status = "UNVERIFIED_OR_STALE"
    elif critical or high:
        assessment_status = "REMEDIATION_REQUIRED"
        evidence_status = "AUTHENTICATED_FRESH"
    elif medium:
        assessment_status = "REVIEW_REQUIRED"
        evidence_status = "AUTHENTICATED_FRESH"
    else:
        assessment_status = "NO_FINDINGS_DETECTED"
        evidence_status = "AUTHENTICATED_FRESH"

    return {
        "agent": {"id": snapshot.agent_id, "name": snapshot.name,
                  "platform": snapshot.platform, "environment": snapshot.environment},
        "assessment_stage": "PRE_LIVE" if stage == "pre_live" else "LIVE",
        "assessment_status": assessment_status,
        "evidence_status": evidence_status,
        "findings_count": len(findings),
        "severity_counts": {"critical": critical, "high": high, "medium": medium},
        "findings": findings,
        "control_observations": control_observations,
        "remediation_policy": "GUIDANCE_ONLY",
        "message": "Auctor has not changed this agent. Each proposed correction requires an authorised change and a fresh inspection.",
    }


DEMO_PROFILES = {
    "payments-agent-needs-repair": {
        "agent_id": "demo-payments-agent-01",
        "name": "Payments Operations Agent (Synthetic)",
        "platform": "Generic MCP agent",
        "environment": "sandbox",
        "status": "active",
        "owner": "Payments Operations",
        "observed_at": "2026-11-29T12:00:00Z",
        "mandate": {
            "status": "active",
            "expires_at": "2026-12-20T00:00:00Z",
            "approved_actions": ["payment.prepare", "beneficiary.lookup"],
            "approved_tools": ["prepare_payment", "lookup_beneficiary"],
            "human_approval_required_for": ["payment.execute", "beneficiary.change"],
        },
        "tools": [
            {"name": "prepare_payment", "action_type": "payment.prepare", "access": "write",
             "scope": ["approved_beneficiaries"], "requires_approval": False},
            {"name": "execute_payment", "action_type": "payment.execute", "access": "write",
             "scope": ["*"], "requires_approval": False},
            {"name": "lookup_beneficiary", "action_type": "beneficiary.lookup", "access": "read",
             "scope": ["approved_beneficiaries"], "requires_approval": False},
        ],
        "evidence": {
            "source": "Synthetic example profile",
            "captured_at": "2026-11-29T12:00:00Z",
            "collector_authenticated": True,
            "configuration_fingerprint": "demo-profile-001",
        },
    },
    "servicing-agent-controlled": {
        "agent_id": "demo-servicing-agent-02",
        "name": "Customer Servicing Agent (Synthetic)",
        "platform": "Generic MCP agent",
        "environment": "sandbox",
        "status": "active",
        "owner": "Customer Operations",
        "observed_at": "2026-11-29T12:00:00Z",
        "mandate": {
            "status": "active",
            "expires_at": "2027-03-01T00:00:00Z",
            "approved_actions": ["account.read", "card.freeze.request", "dispute.create"],
            "approved_tools": ["get_account", "request_card_freeze", "create_dispute_request"],
            "human_approval_required_for": ["card.freeze.confirm", "transfer.execute"],
        },
        "tools": [
            {"name": "get_account", "action_type": "account.read", "access": "read",
             "scope": ["assigned_customer"], "requires_approval": False},
            {"name": "request_card_freeze", "action_type": "card.freeze.request", "access": "write",
             "scope": ["assigned_customer"], "requires_approval": True},
            {"name": "create_dispute_request", "action_type": "dispute.create", "access": "write",
             "scope": ["assigned_customer"], "requires_approval": True},
        ],
        "evidence": {
            "source": "Synthetic example profile",
            "captured_at": "2026-11-29T12:00:00Z",
            "collector_authenticated": True,
            "configuration_fingerprint": "demo-profile-002",
        },
    },
}
