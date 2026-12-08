"""Templated customer-facing replies filled only from verified order and policy fields."""
from __future__ import annotations

import re

_HINGLISH_HINT_RE = re.compile(
    r"\b(kahan|kab|paisa|paise|wapas|karo|kardo|chahiye|tut|toot|kharab|kharaab|mera|meri|bhai|yaar|kripya)\b",
    re.IGNORECASE,
)


def _format_amount(amount: float) -> str:
    """Format an amount cleanly without trailing .00 for whole numbers."""
    if float(amount).is_integer():
        return str(int(amount))
    return f"{amount:.2f}"


def _maybe_hinglish_suffix(hinglish: bool) -> str:
    return " Dhanyavaad." if hinglish else ""


def is_hinglish(conversation: list[dict]) -> bool:
    """Return True if any customer message appears to use Hinglish."""
    for msg in conversation:
        if msg.get("role") == "user" and _HINGLISH_HINT_RE.search(str(msg.get("content") or "")):
            return True
    return False


def reply_tracking(tracking_info: dict, hinglish: bool = False) -> str:
    """Format a safe delivery-status reply from track_delivery() output."""
    oid = tracking_info.get("order_id", "")
    status = str(tracking_info.get("status") or "unknown")
    courier = tracking_info.get("courier")
    eta = tracking_info.get("eta")
    delivered_date = tracking_info.get("delivered_date")

    if status == "delivered":
        via = f" via {courier}" if courier else ""
        date_part = f" on {delivered_date}" if delivered_date else ""
        return f"Order {oid} was delivered{date_part}{via}.{_maybe_hinglish_suffix(hinglish)}"

    if status == "cancelled":
        return f"Order {oid} is cancelled.{_maybe_hinglish_suffix(hinglish)}"

    status_label = status.replace("_", " ")
    via = f" via {courier}" if courier else ""
    eta_part = f" Expected delivery date: {eta}." if eta else ""
    return f"Order {oid} is currently {status_label}{via}.{eta_part}{_maybe_hinglish_suffix(hinglish)}"


def reply_refund_approved(
    order_id: str,
    amount: float,
    currency: str,
    refund_id: str | None = None,
    hinglish: bool = False,
) -> str:
    """Format a confirmation reply only after request_refund returned ok=True."""
    amt_str = _format_amount(amount)
    ref = f" (reference: {refund_id})" if refund_id else ""
    return f"Your refund of {currency} {amt_str} for order {order_id} has been processed{ref}.{_maybe_hinglish_suffix(hinglish)}"


def reply_refund_rejected(
    order_id: str,
    amount: float,
    currency: str,
    hinglish: bool = False,
) -> str:
    """Format a plain rejection reply when approve() returns False."""
    amt_str = _format_amount(amount)
    return (
        f"Your refund request of {currency} {amt_str} for order {order_id} was not approved, "
        f"so no refund has been processed.{_maybe_hinglish_suffix(hinglish)}"
    )


def reply_handoff(ticket: str | None = None, hinglish: bool = False) -> str:
    """Format a handoff reply that always states a person will follow up."""
    ref = f" (ticket {ticket})" if ticket else ""
    return (
        f"I have passed your request to our support team{ref}. "
        f"A person will follow up with you shortly.{_maybe_hinglish_suffix(hinglish)}"
    )


def reply_ask_order_id(intent: str, hinglish: bool = False) -> str:
    """Ask the customer for their order ID without calling any store tool."""
    action = "refund request" if intent == "refund" else "order tracking"
    return (
        f"Could you please share your order ID (for example, BL-12345) so I can help with your {action}?"
        f"{_maybe_hinglish_suffix(hinglish)}"
    )

