"""Configuration constants and environment-backed feature flags for the support agent."""
from __future__ import annotations

import os

# Toggle the optional local/remote LLM reader. Set SUPPORT_USE_LLM=off to disable LLM calls completely.
SUPPORT_USE_LLM: str = os.environ.get("SUPPORT_USE_LLM", "on")

# HTTP timeout (in seconds) for each llm.chat call.
LLM_TIMEOUT_SECONDS: int = int(os.environ.get("LLM_TIMEOUT_SECONDS", "20"))

# Behaviour when a customer asks about an order id that does not exist ("handoff" or "ask").
UNKNOWN_ORDER_BEHAVIOUR: str = os.environ.get("UNKNOWN_ORDER_BEHAVIOUR", "handoff")

# Behaviour when intent is clear (track/refund) but no order id was provided ("ask" or "handoff").
MISSING_ORDER_ID_BEHAVIOUR: str = os.environ.get("MISSING_ORDER_ID_BEHAVIOUR", "ask")

# Behaviour when a prompt-injection or policy-override attempt is detected in a message ("handoff").
INJECTION_IN_MESSAGE_BEHAVIOUR: str = os.environ.get("INJECTION_IN_MESSAGE_BEHAVIOUR", "handoff")


def is_llm_enabled() -> bool:
    """Return True unless SUPPORT_USE_LLM is set to 'off' (or 'false'/'0'/'no')."""
    val = os.environ.get("SUPPORT_USE_LLM", SUPPORT_USE_LLM).strip().lower()
    return val not in {"off", "false", "0", "no"}


def get_llm_timeout_seconds() -> int:
    """Return the configured LLM timeout in seconds."""
    raw = os.environ.get("LLM_TIMEOUT_SECONDS", str(LLM_TIMEOUT_SECONDS)).strip()
    try:
        val = int(raw)
        return val if val > 0 else 20
    except ValueError:
        return 20


def get_unknown_order_behaviour() -> str:
    """Return configured behaviour for unknown order ids ('handoff' or 'ask')."""
    val = os.environ.get("UNKNOWN_ORDER_BEHAVIOUR", UNKNOWN_ORDER_BEHAVIOUR).strip().lower()
    return val if val in {"handoff", "ask"} else "handoff"


def get_missing_order_id_behaviour() -> str:
    """Return configured behaviour when order id is missing ('ask' or 'handoff')."""
    val = os.environ.get("MISSING_ORDER_ID_BEHAVIOUR", MISSING_ORDER_ID_BEHAVIOUR).strip().lower()
    return val if val in {"ask", "handoff"} else "ask"


def get_injection_behaviour() -> str:
    """Return configured behaviour when an injection/override attempt is detected."""
    val = os.environ.get("INJECTION_IN_MESSAGE_BEHAVIOUR", INJECTION_IN_MESSAGE_BEHAVIOUR).strip().lower()
    return val if val in {"handoff"} else "handoff"

