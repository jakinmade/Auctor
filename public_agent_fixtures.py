"""Pinned public source-code examples for Auctor's assessment harness.

These are static repository-derived fixtures. They are not claimed to be running
production agents, and GitHub source content is not live deployment evidence.
"""
from datetime import datetime, timezone

from assurance import AgentSnapshot, EvidenceSnapshot, MandateSnapshot, ToolSnapshot

PUBLIC_PROFILES = {
    "safr-payment-agent": {
        "label": "SAFR Payment Agent",
        "category": "Financial payment agent",
        "repository": "https://github.com/mdjmay/safr-agent",
        "commit": "87af146aaac99e7e2156041f1766a260a7f12d94",
        "summary": "Payment agent with configured task boundaries, value limits, a risk-tiered authorisation check, a human-in-the-loop gate and an audit ledger.",
        "basis": [
            "AgentConfig defines payment rails, purposes, currencies, transaction and daily limits.",
            "The default HITL gate asks for input through the agent process console when the amount exceeds its threshold; non-interactive mode escalates.",
            "Audit signing is configurable and disabled by default in AgentConfig.",
        ],
    },
    "safeledger-banking-assistant": {
        "label": "SafeLedger Banking Assistant",
        "category": "Banking assistant",
        "repository": "https://github.com/farihaNaqvi/safeledger",
        "commit": "1d20753bced8ed8f8ce9bd6fa8b318c2bd98217b",
        "summary": "Banking assistant whose model can request actions, while a separate customer confirmation path completes them.",
        "basis": [
            "Write tools create pending actions; the model does not receive a confirmation tool.",
            "Confirmation is a separate HTTP action outside the model turn loop.",
            "The implementation describes signed identity headers, idempotency keys, ownership checks and audit events.",
            "The reviewed source does not provide a formal agent-specific delegation mandate in the inspected architecture and README.",
        ],
    },
}


def build_public_snapshot(profile_id: str, *, now: datetime | None = None) -> AgentSnapshot:
    """Build a reproducible, source-attributed snapshot from inspected public code."""
    now = now or datetime.now(timezone.utc)
    if profile_id not in PUBLIC_PROFILES:
        raise KeyError(profile_id)
    profile = PUBLIC_PROFILES[profile_id]
    source = f'{profile["repository"]}/commit/{profile["commit"]}'

    if profile_id == "safr-payment-agent":
        tools = [
            ToolSnapshot(
                name="PaymentAgent.execute",
                action_type="payment.execute",
                access="write",
                scope=[
                    "rails:paynow,promptpay,duitnow,instapay,upi,stripe,nium",
                    "purposes:supplier_payment,payroll,remittance,invoice_settlement",
                    "currencies:SGD,USD,THB,MYR,PHP,INR,IDR,VND",
                ],
                requires_approval=True,
                approval_mode="inline_cli",
            )
        ]
        audit_signing = False
    else:
        tools = [
            ToolSnapshot(name="list_accounts", action_type="account.read", access="read",
                         scope=["assigned_customer"]),
            ToolSnapshot(name="get_balance", action_type="balance.read", access="read",
                         scope=["assigned_customer"]),
            ToolSnapshot(name="search_transactions", action_type="transaction.search", access="read",
                         scope=["assigned_customer"]),
            ToolSnapshot(name="request_card_freeze", action_type="card.freeze.request", access="write",
                         scope=["assigned_customer"], requires_approval=True,
                         approval_mode="independent_service"),
            ToolSnapshot(name="request_transfer", action_type="transfer.request", access="write",
                         scope=["assigned_customer"], requires_approval=True,
                         approval_mode="independent_service"),
            ToolSnapshot(name="request_dispute", action_type="dispute.request", access="write",
                         scope=["assigned_customer"], requires_approval=True,
                         approval_mode="independent_service"),
        ]
        audit_signing = None

    return AgentSnapshot(
        agent_id=profile_id,
        name=profile["label"],
        platform="Public source-code review",
        environment="sandbox",
        status="unknown",
        owner=None,
        observed_at=now,
        mandate=MandateSnapshot(status="unknown"),
        tools=tools,
        evidence=EvidenceSnapshot(
            source=source,
            captured_at=now,
            collector_authenticated=False,
            configuration_fingerprint=profile["commit"],
        ),
        audit_signing_enabled=audit_signing,
    )
