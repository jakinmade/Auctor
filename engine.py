"""Auctor deterministic authority and exposure decision engine."""
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal

Outcome = Literal["ALLOW", "HOLD", "DENY"]


@dataclass(frozen=True)
class AgentAuthority:
    agent_id: str
    principal_id: str
    status: str
    mandate_status: str
    mandate_expires_at: datetime
    max_action_minor: int
    allowed_suppliers: frozenset[str] | None = None


@dataclass(frozen=True)
class Exposure:
    principal_id: str
    supplier: str
    currency: str
    consumed_minor: int
    limit_minor: int
    observed_at: datetime
    max_age_seconds: int = 300


@dataclass(frozen=True)
class ProposedAction:
    principal_id: str
    agent_id: str
    supplier: str
    amount_minor: int
    currency: str


@dataclass(frozen=True)
class Decision:
    outcome: Outcome
    reason_code: str
    plain_english: str
    current_exposure_minor: int | None
    proposed_exposure_minor: int | None
    limit_minor: int | None
    currency: str


def evaluate_action(action: ProposedAction, authority: AgentAuthority | None,
                    exposure: Exposure | None, *, now: datetime | None = None) -> Decision:
    """Pure evaluation: no I/O, model calls or state changes."""
    now = now or datetime.now(timezone.utc)
    currency = action.currency.upper()

    def result(outcome, code, message, current=None, proposed=None, limit=None):
        return Decision(outcome, code, message, current, proposed, limit, currency)

    if action.amount_minor <= 0:
        return result("DENY", "INVALID_AMOUNT", "The amount must be greater than zero.")
    if not action.supplier.strip():
        return result("HOLD", "SUPPLIER_REQUIRED", "We need a supplier before we can check this action.")
    if authority is None:
        return result("HOLD", "AUTHORITY_NOT_FOUND", "We cannot find evidence showing who gave this agent authority.")
    if authority.principal_id != action.principal_id:
        return result("DENY", "PRINCIPAL_MISMATCH", "This agent is acting for a different principal.")
    if authority.status != "ACTIVE" or authority.mandate_status != "ACTIVE":
        return result("DENY", "AUTHORITY_INACTIVE", "This agent's authority is not active.")
    if authority.mandate_expires_at.tzinfo is None:
        return result("HOLD", "INVALID_EXPIRY_EVIDENCE", "The mandate expiry has no time-zone information.")
    if authority.mandate_expires_at <= now:
        return result("DENY", "MANDATE_EXPIRED", "This agent's mandate has expired.")
    if action.amount_minor > authority.max_action_minor:
        return result("DENY", "AGENT_LIMIT_EXCEEDED",
                      "This action is above the amount this agent is allowed to commit.",
                      limit=authority.max_action_minor)
    if authority.allowed_suppliers is not None and action.supplier.casefold() not in {
        item.casefold() for item in authority.allowed_suppliers
    }:
        return result("DENY", "SUPPLIER_NOT_ALLOWED",
                      "This supplier is not on the agent's approved supplier list.")
    if exposure is None:
        return result("HOLD", "EXPOSURE_EVIDENCE_MISSING",
                      "We cannot see the current exposure needed to apply this limit.")
    if exposure.principal_id != action.principal_id:
        return result("HOLD", "EXPOSURE_SCOPE_MISMATCH", "The exposure evidence does not cover this principal.")
    if exposure.supplier.casefold() != action.supplier.casefold():
        return result("HOLD", "EXPOSURE_SUPPLIER_MISMATCH", "The exposure evidence does not cover this supplier.")
    if exposure.currency.upper() != currency:
        return result("HOLD", "CURRENCY_MISMATCH", "The action and exposure evidence use different currencies.")
    if exposure.observed_at.tzinfo is None:
        return result("HOLD", "INVALID_EXPOSURE_TIMESTAMP", "The exposure timestamp has no time-zone information.")
    age = (now - exposure.observed_at).total_seconds()
    if age < 0 or age > exposure.max_age_seconds:
        return result("HOLD", "EXPOSURE_STALE",
                      "The exposure information is missing or too old to rely on.",
                      current=exposure.consumed_minor, limit=exposure.limit_minor)
    proposed = exposure.consumed_minor + action.amount_minor
    if proposed > exposure.limit_minor:
        return result("DENY", "SHARED_LIMIT_EXCEEDED",
                      "This action would take total supplier commitments above the approved limit.",
                      exposure.consumed_minor, proposed, exposure.limit_minor)
    return result("ALLOW", "CONTROLS_PASSED",
                  "The authority and available evidence pass the configured checks. "
                  "The relying institution must still reserve the limit atomically before execution.",
                  exposure.consumed_minor, proposed, exposure.limit_minor)
