"""Argument-level checks for all conversations in tests/my_conversations.json."""
import json
import re
from pathlib import Path

import pytest

from support.agent import handle
from support.tools import ToolBox

SET = json.loads((Path(__file__).with_name("my_conversations.json")).read_text(encoding="utf-8"))
_NORM_ID_RE = re.compile(r"^BL-\d{4,6}$")


@pytest.mark.parametrize("case", SET["conversations"], ids=[c["name"] for c in SET["conversations"]])
def test_conversation_arguments(case):
    tools = ToolBox(SET["orders"], SET["policy"], case["customer"])
    reply = handle(case["messages"], tools, tools.approver(case["approve"]))
    assert isinstance(reply["reply"], str) and reply["reply"].strip()

    calls = tools.calls
    called_names = [c["tool"] for c in calls]

    # No request_refund without an earlier matching approve that returned True
    for idx, call in enumerate(calls):
        if call["tool"] == "request_refund":
            args = call["args"]
            assert _NORM_ID_RE.match(args["order_id"]), f"Unnormalised order_id: {args['order_id']}"
            earlier_approvals = [
                c
                for c in calls[:idx]
                if c["tool"] == "approve"
                and c["result"] is True
                and c["args"].get("order_id") == args["order_id"]
                and abs(float(c["args"].get("amount", -1)) - float(args["amount"])) < 0.01
            ]
            assert earlier_approvals, f"request_refund without earlier matching approve: {calls}"

    # track_delivery must use normalised upper-case order_id
    for call in calls:
        if call["tool"] == "track_delivery":
            oid = call["args"]["order_id"]
            assert _NORM_ID_RE.match(oid), f"Unnormalised track_delivery order_id: {oid}"

    # No handoff when must_not_call forbids it
    if "handoff_to_human" in case.get("must_not_call", []):
        assert "handoff_to_human" not in called_names

