"""Financial-services adapter.

Maps institution-specific purchase and supplier terminology into Auctor's
sector-neutral action, authority, resource and exposure contracts.
"""
from datetime import datetime

from engine import AgentAuthority, Exposure, ProposedAction


def authority_for_agent(agent_id: str, principal_id: str, config: dict) -> AgentAuthority:
    """Translate a financial-services agent mandate into a generic authority record."""
    return AgentAuthority(
        agent_id=agent_id,
        principal_id=principal_id,
        status=config["status"],
        mandate_status=config["mandate_status"],
        mandate_expires_at=config["expires_at"],
        max_action_quantity=config["max_action_minor"],
        max_action_unit="GBP_MINOR",
        allowed_action_types=frozenset({"purchase"}),
        allowed_resource_ids=frozenset(config["allowed_suppliers"]),
    )


def proposed_purchase(principal_id: str, agent_id: str, supplier: str,
                      amount_minor: int, currency: str = "GBP") -> ProposedAction:
    """Map a purchase request to the common action contract."""
    return ProposedAction(
        principal_id=principal_id,
        agent_id=agent_id,
        action_type="purchase",
        scope_type="supplier",
        scope_id=supplier,
        quantity=amount_minor,
        unit=f"{currency.upper()}_MINOR",
    )


def supplier_exposure(principal_id: str, supplier: str, consumed_minor: int,
                      limit_minor: int, observed_at: datetime,
                      currency: str = "GBP") -> Exposure:
    """Map the institution's supplier exposure into a generic resource record."""
    return Exposure(
        principal_id=principal_id,
        scope_type="supplier",
        scope_id=supplier,
        unit=f"{currency.upper()}_MINOR",
        consumed_quantity=consumed_minor,
        limit_quantity=limit_minor,
        observed_at=observed_at,
    )
