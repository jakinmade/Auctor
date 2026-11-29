"""Auctor's sector-independent authority and exposure decision engine."""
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
    max_action_quantity: int | None = None
    max_action_unit: str | None = None
    allowed_action_types: frozenset[str] | None = None
    allowed_resource_ids: frozenset[str] | None = None


@dataclass(frozen=True)
class Exposure:
    principal_id: str
    scope_type: str
    scope_id: str
    unit: str
    consumed_quantity: int
    limit_quantity: int
    observed_at: datetime
    max_age_seconds: int = 300


@dataclass(frozen=True)
class ProposedAction:
    principal_id: str
    agent_id: str
    action_type: str
    scope_type: str
    scope_id: str
    quantity: int
    unit: str


@dataclass(frozen=True)
class Decision:
    outcome: Outcome
    reason_code: str
    plain_english: str
    current_quantity: int | None
    proposed_quantity: int | None
    limit_quantity: int | None
    unit: str


def evaluate_action(action: ProposedAction, authority: AgentAuthority | None,
                    exposure: Exposure | None, *, now: datetime | None = None) -> Decision:
    """Evaluate an action without I/O, model calls, side effects or domain assumptions."""
    now = now or datetime.now(timezone.utc)
    unit = action.unit.strip().upper()

    def result(outcome, code, message, current=None, proposed=None, limit=None):
        return Decision(outcome, code, message, current, proposed, limit, unit)

    if action.quantity <= 0:
        return result("DENY", "INVALID_QUANTITY", "The requested quantity must be greater than zero.")
    if not action.action_type.strip() or not action.scope_type.strip() or not action.scope_id.strip() or not unit:
        return result("HOLD", "ACTION_CONTEXT_INCOMPLETE", "We need the action and resource details before we can check authority.")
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
    if authority.allowed_action_types is not None and action.action_type.casefold() not in {
        item.casefold() for item in authority.allowed_action_types
    }:
        return result("DENY", "ACTION_NOT_ALLOWED", "This type of action is not included in the agent's authority.")
    if authority.allowed_resource_ids is not None and action.scope_id.casefold() not in {
        item.casefold() for item in authority.allowed_resource_ids
    }:
        return result("DENY", "RESOURCE_NOT_ALLOWED", "This resource is not included in the agent's approved scope.")
    if authority.max_action_quantity is not None:
        if not authority.max_action_unit or authority.max_action_unit.upper() != unit:
            return result("HOLD", "AUTHORITY_UNIT_MISMATCH", "The agent limit is not expressed in the same unit as this action.")
        if action.quantity > authority.max_action_quantity:
            return result("DENY", "ACTION_LIMIT_EXCEEDED", "This action is above the amount or quantity this agent is allowed to commit.", limit=authority.max_action_quantity)
    if exposure is None:
        return result("HOLD", "EXPOSURE_EVIDENCE_MISSING", "We cannot see the current exposure needed to apply this limit.")
    if exposure.principal_id != action.principal_id:
        return result("HOLD", "EXPOSURE_PRINCIPAL_MISMATCH", "The exposure evidence does not cover this principal.")
    if exposure.scope_type.casefold() != action.scope_type.casefold() or exposure.scope_id.casefold() != action.scope_id.casefold():
        return result("HOLD", "EXPOSURE_SCOPE_MISMATCH", "The exposure evidence does not cover this resource.")
    if exposure.unit.upper() != unit:
        return result("HOLD", "EXPOSURE_UNIT_MISMATCH", "The action and exposure evidence use different units.")
    if exposure.observed_at.tzinfo is None:
        return result("HOLD", "INVALID_EXPOSURE_TIMESTAMP", "The exposure timestamp has no time-zone information.")
    age = (now - exposure.observed_at).total_seconds()
    if age < 0 or age > exposure.max_age_seconds:
        return result("HOLD", "EXPOSURE_STALE", "The exposure information is missing or too old to rely on.",
                      current=exposure.consumed_quantity, limit=exposure.limit_quantity)
    proposed = exposure.consumed_quantity + action.quantity
    if proposed > exposure.limit_quantity:
        return result("DENY", "SHARED_LIMIT_EXCEEDED",
                      "This action would take total commitments above the approved limit.",
                      exposure.consumed_quantity, proposed, exposure.limit_quantity)
    return result("ALLOW", "CONTROLS_PASSED",
                  "The authority and available evidence pass the configured checks. "
                  "The relying system must still reserve the shared limit before execution.",
                  exposure.consumed_quantity, proposed, exposure.limit_quantity)
