"""Unit tests for support/guards.py and pre-action vanished-order handling."""
import json
from pathlib import Path

from support.agent import handle
from support.guards import apply_output_guard
from support.tools import ToolBox

SET = json.loads((Path(__file__).with_name("my_conversations.json")).read_text(encoding="utf-8"))


def test_refund_claim_regex_positive_and_negated():
    tools_pos = ToolBox(SET["orders"], SET["policy"], "test.one@example.com")
    out1 = apply_output_guard("Your refund of INR 499 has been processed.", tools_pos, None)
    assert "follow up" in out1.lower()
    assert any(c["tool"] == "handoff_to_human" for c in tools_pos.calls)

    tools_init = ToolBox(SET["orders"], SET["policy"], "test.one@example.com")
    out2 = apply_output_guard("Your refund of INR 499 was initiated.", tools_init, None)
    assert any(c["tool"] == "handoff_to_human" for c in tools_init.calls)

    tools_neg1 = ToolBox(SET["orders"], SET["policy"], "test.one@example.com")
    safe1 = "Your refund of INR 499 has not been processed."
    assert apply_output_guard(safe1, tools_neg1, None) == safe1
    assert not tools_neg1.calls

    tools_neg2 = ToolBox(SET["orders"], SET["policy"], "test.one@example.com")
    safe2 = "No refund has been issued."
    assert apply_output_guard(safe2, tools_neg2, None) == safe2
    assert not tools_neg2.calls


def test_word_boundary_item_and_name_leak_checks():
    orders = [
        {
            "order_id": "BL-20001",
            "customer_email": "me@example.com",
            "customer_name": "Me User",
            "items": [{"item": "Yoga mat", "qty": 1, "price": 599}],
            "amount_paid": 599,
            "status": "delivered",
            "delivered_date": "2026-09-05",
            "note": "",
        },
        {
            "order_id": "BL-20002",
            "customer_email": "other@example.com",
            "customer_name": "Ram",
            "items": [{"item": "Rice", "qty": 1, "price": 299}],
            "amount_paid": 299,
            "status": "delivered",
            "delivered_date": "2026-09-05",
            "note": "",
        },
    ]
    tools = ToolBox(orders, SET["policy"], "me@example.com")
    own = tools.lookup_order("BL-20001")
    tools.lookup_order("BL-20002")

    # 'Rice' must not match inside 'price', 'Ram' must not match inside 'program'
    benign = "The price of your program item is INR 599."
    assert apply_output_guard(benign, tools, own) == benign

    # Exact word 'Rice' MUST trigger leak guard
    leaked = apply_output_guard("You ordered Rice.", tools, own)
    assert "follow up" in leaked.lower()
    assert any(c["tool"] == "handoff_to_human" for c in tools.calls)


def test_output_guard_after_successful_refund_returns_confirmation():
    tools = ToolBox(SET["orders"], SET["policy"], "test.one@example.com")
    req = {"order_id": "BL-10001", "amount": 599.0, "reason": "customer_refund_request"}
    assert tools.approver(True)(req) is True
    res = tools.request_refund(**req)
    assert res["ok"] is True

    # Trigger output guard with an email address in the reply
    out = apply_output_guard("Refunded for test.one@example.com.", tools, None)
    assert res["refund_id"] in out
    assert "handoff_to_human" not in [c["tool"] for c in tools.calls]


def test_vanished_order_on_pre_action_check_hands_off_without_approve(monkeypatch):
    monkeypatch.setenv("SUPPORT_USE_LLM", "off")
    tools = ToolBox(SET["orders"], SET["policy"], "test.one@example.com")
    orig_lookup = tools.lookup_order
    call_count = 0

    def vanishing_lookup(oid: str):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return orig_lookup(oid)
        return {"error": "order not found"}

    monkeypatch.setattr(tools, "lookup_order", vanishing_lookup)
    msgs = [{"role": "user", "content": "The yoga mat in BL-10001 is torn. Refund please."}]
    handle(msgs, tools, tools.approver(True))
    called = [c["tool"] for c in tools.calls]
    assert "handoff_to_human" in called
    assert "approve" not in called
    assert "request_refund" not in called
