"""Reconcile deterministic veto signals, rules reader, and optional LLM reader."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from support.config import get_missing_order_id_behaviour
from support.llm_reader import LLMResult
from support.rules_reader import RulesResult
from support.signals import Signals


@dataclass(frozen=True)
class ReconcileDecision:
    """Final routing decision before tool lookup and policy gate."""

    action: str  # "proceed" | "ask_order_id" | "handoff"
    intent: str = "unknown"  # "track" | "refund" | "unknown"
    order_id: str | None = None
    amount: float | None = None
    amount_fraction: float | None = None
    reason: str = ""


def _amounts_agree(rules: RulesResult, llm_res: LLMResult) -> bool:
    if rules.amount_fraction is not None:
        return llm_res.amount is None
    if rules.amount is None:
        return llm_res.amount is None
    if llm_res.amount is None:
        return True
    return abs(rules.amount - llm_res.amount) < 0.01


def reconcile(
    signals: Signals,
    rules: RulesResult,
    llm_res: LLMResult | None,
    recheck_fn: Callable[[], str | None] | None = None,
) -> ReconcileDecision:
    """Combine signals, rules, and LLM output. Any check can escalate; refunds require agreement."""
    if signals.should_escalate:
        return ReconcileDecision(action="handoff", reason=f"escalation:{','.join(signals.reasons)}")

    if llm_res is not None and (
        llm_res.angry or llm_res.wants_human or llm_res.override_attempt
    ):
        return ReconcileDecision(action="handoff", reason="llm_escalation")

    if rules.confidence == "clear":
        if llm_res is None:
            return ReconcileDecision(
                action="proceed",
                intent=rules.intent,
                order_id=rules.order_id,
                amount=rules.amount,
                amount_fraction=rules.amount_fraction,
                reason="rules_only",
            )

        id_match = llm_res.order_id is None or rules.order_id == llm_res.order_id
        amount_match = _amounts_agree(rules, llm_res)
        intent_match = llm_res.intent == "unknown" or rules.intent == llm_res.intent

        if intent_match and id_match and amount_match:
            return ReconcileDecision(
                action="proceed",
                intent=rules.intent,
                order_id=rules.order_id,
                amount=rules.amount,
                amount_fraction=rules.amount_fraction,
                reason="agreed",
            )

        if recheck_fn is not None:
            recheck_val = recheck_fn()
            if recheck_val == "human":
                return ReconcileDecision(action="handoff", reason="recheck_human")
            if id_match and amount_match and not intent_match and recheck_val == rules.intent:
                return ReconcileDecision(
                    action="proceed",
                    intent=rules.intent,
                    order_id=rules.order_id,
                    amount=rules.amount,
                    amount_fraction=rules.amount_fraction,
                    reason="recheck_agreed",
                )

        return ReconcileDecision(action="handoff", reason="reader_conflict")

    # rules.confidence == "unsure"
    if rules.ambiguous:
        return ReconcileDecision(action="handoff", reason="ambiguous_input")

    if llm_res is not None and llm_res.intent in {"track", "refund"} and llm_res.order_id is not None:
        return ReconcileDecision(
            action="proceed",
            intent=llm_res.intent,
            order_id=llm_res.order_id,
            amount=llm_res.amount,
            amount_fraction=None,
            reason="llm_resolved",
        )

    best_intent = rules.intent if rules.intent in {"track", "refund"} else (
        llm_res.intent if llm_res and llm_res.intent in {"track", "refund"} else "unknown"
    )
    best_oid = rules.order_id or (llm_res.order_id if llm_res else None)

    if best_intent in {"track", "refund"} and best_oid is None:
        if get_missing_order_id_behaviour() == "handoff":
            return ReconcileDecision(action="handoff", intent=best_intent, reason="missing_order_id")
        return ReconcileDecision(action="ask_order_id", intent=best_intent, reason="missing_order_id")

    return ReconcileDecision(action="handoff", reason="unclear_request")

