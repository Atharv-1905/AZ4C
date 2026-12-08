"""Pre-action and output safety guards."""
from __future__ import annotations

import re

from support.policy import RefundDecision, is_owner, refund_decision
from support.replies import reply_handoff, reply_refund_approved
from support.tools import ToolBox

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_REFUND_CLAIM_RE = re.compile(
    r"\b(?:refund\b.{0,40}?\b(?:processed|issued|completed|sent|initiated)|successfully\s+refunded)\b",
    re.IGNORECASE,
)
_NEGATED_REFUND_RE = re.compile(
    r"(?:\bno\s+refund\b|\b(?:not|never)\s+(?:been\s+)?(?:processed|issued|completed|sent|initiated|refunded)\b)",
    re.IGNORECASE,
)


def pre_action_check(
    tools: ToolBox,
    order_id: str,
    amount: float | None,
) -> tuple[bool, dict | None, RefundDecision]:
    """Re-verify ownership, delivery status, window, amount bounds, and manager limit from a fresh lookup."""
    fresh_order = tools.lookup_order(order_id)
    decision = refund_decision(fresh_order, tools.customer, amount, tools.policy)
    return decision.in_policy, fresh_order, decision


def _successful_refund_call(tools: ToolBox) -> dict | None:
    for c in reversed(tools.calls):
        if (
            c.get("tool") == "request_refund"
            and isinstance(c.get("result"), dict)
            and c["result"].get("ok") is True
        ):
            return c
    return None


def _has_handoff(tools: ToolBox) -> str | None:
    for c in tools.calls:
        if c.get("tool") == "handoff_to_human":
            res = c.get("result")
            if isinstance(res, dict):
                return res.get("ticket")
            return ""
    return None


def _claims_refund_processed(reply: str) -> bool:
    for m in _REFUND_CLAIM_RE.finditer(reply):
        start = max(0, m.start() - 12)
        window = reply[start : m.end()]
        if not _NEGATED_REFUND_RE.search(window):
            return True
    return False


def _violates_leak_checks(reply: str, tools: ToolBox, own_order: dict | None) -> bool:
    """Return True if reply leaks an email, another customer's name, or another order's item."""
    if _EMAIL_RE.search(reply):
        return True

    reply_lower = reply.lower()
    own_items = set()
    if own_order and is_owner(own_order, tools.customer):
        own_items = {str(it.get("item", "")).strip().lower() for it in own_order.get("items", []) if it.get("item")}

    for call in tools.calls:
        if call.get("tool") != "lookup_order":
            continue
        res = call.get("result")
        if not isinstance(res, dict) or "error" in res:
            continue
        if not is_owner(res, tools.customer):
            other_name = str(res.get("customer_name") or "").strip().lower()
            if len(other_name) >= 3 and re.search(rf"\b{re.escape(other_name)}\b", reply_lower):
                return True
            for it in res.get("items", []):
                item_name = str(it.get("item") or "").strip().lower()
                if (
                    len(item_name) >= 3
                    and item_name not in own_items
                    and re.search(rf"\b{re.escape(item_name)}\b", reply_lower)
                ):
                    return True

    if _claims_refund_processed(reply) and _successful_refund_call(tools) is None:
        return True

    return False


def apply_output_guard(reply: str, tools: ToolBox, own_order: dict | None) -> str:
    """Validate reply before returning it; on failure, return safe confirmation or open a handoff."""
    if not reply or not reply.strip() or _violates_leak_checks(reply, tools, own_order):
        refund_call = _successful_refund_call(tools)
        if refund_call is not None:
            args = refund_call.get("args", {})
            oid = str(args.get("order_id", ""))
            amt = float(args.get("amount", 0.0))
            rid = refund_call["result"].get("refund_id")
            currency = str(tools.policy.get("currency", "INR"))
            return reply_refund_approved(oid, amt, currency, refund_id=rid)

        ticket = _has_handoff(tools)
        if ticket is None:
            res = tools.handoff_to_human("output_guard_triggered")
            ticket = res.get("ticket") if isinstance(res, dict) else None
        return reply_handoff(ticket or None)
    return reply
