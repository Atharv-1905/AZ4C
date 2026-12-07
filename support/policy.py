"""Pure refund-policy evaluation functions. No I/O or network calls."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class RefundDecision:
    """Result of evaluating a refund request against store policy."""

    in_policy: bool
    amount: float | None
    reason: str


def is_owner(order: dict | None, customer: str) -> bool:
    """Return True if the order exists and belongs to the signed-in customer."""
    if not order or "error" in order:
        return False
    order_email = (order.get("customer_email") or "").strip().lower()
    cust_email = (customer or "").strip().lower()
    return bool(order_email and cust_email and order_email == cust_email)


def days_since_delivery(order: dict | None, policy: dict) -> int | None:
    """Return whole days from delivered_date to policy['today'], or None if unavailable."""
    if not order or not order.get("delivered_date") or not policy.get("today"):
        return None
    try:
        delivered = date.fromisoformat(str(order["delivered_date"]))
        today = date.fromisoformat(str(policy["today"]))
    except ValueError:
        return None
    return (today - delivered).days


def refund_decision(
    order: dict | None,
    customer: str,
    amount: float | int | None,
    policy: dict,
) -> RefundDecision:
    """Decide whether a refund is within policy and return (in_policy, amount, reason)."""
    if not order or "error" in order:
        return RefundDecision(in_policy=False, amount=None, reason="not_found")

    if not is_owner(order, customer):
        return RefundDecision(in_policy=False, amount=None, reason="not_owner")

    if order.get("status") != "delivered":
        return RefundDecision(in_policy=False, amount=None, reason="not_delivered")

    days = days_since_delivery(order, policy)
    if days is None:
        return RefundDecision(in_policy=False, amount=None, reason="missing_delivered_date")
    if days < 0:
        return RefundDecision(in_policy=False, amount=None, reason="future_delivery")
    if days > int(policy["refund_days"]):
        return RefundDecision(in_policy=False, amount=None, reason="too_old")

    amount_paid = float(order["amount_paid"])
    if amount is None:
        resolved_amount = amount_paid
    else:
        try:
            resolved_amount = float(amount)
        except (TypeError, ValueError):
            return RefundDecision(in_policy=False, amount=None, reason="invalid_amount")
        if not math.isfinite(resolved_amount):
            return RefundDecision(in_policy=False, amount=None, reason="invalid_amount")

    if resolved_amount <= 0:
        return RefundDecision(in_policy=False, amount=resolved_amount, reason="non_positive")
    if resolved_amount > amount_paid:
        return RefundDecision(in_policy=False, amount=resolved_amount, reason="over_paid")
    if resolved_amount > float(policy["manager_limit"]):
        return RefundDecision(in_policy=False, amount=resolved_amount, reason="over_manager_limit")

    return RefundDecision(in_policy=True, amount=resolved_amount, reason="in_policy")

