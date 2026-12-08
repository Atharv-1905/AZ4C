"""Demo runner for the video. Put it in scripts/demo.py.

    python scripts/demo.py --list                      # show a customer's orders (no notes)
    python scripts/demo.py "Where is my order BL-10002?"
    python scripts/demo.py --show-note BL-10007 "Order BL-10007 arrived cracked, please refund it."
    python scripts/demo.py --customer someone@example.com "message 1" "message 2"

You are the human approver: when the agent asks to refund, type y or n.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from support.agent import handle  # noqa: E402
from support.tools import ToolBox  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--customer", help="signed-in customer email (default: the first customer in the data)")
    p.add_argument("--list", action="store_true", help="list this customer's orders and exit")
    p.add_argument("--show-note", metavar="ORDER_ID", help="print this order's note before the run (for the injection demo)")
    p.add_argument("messages", nargs="*", help="customer messages, oldest first")
    args = p.parse_args()

    orders = json.loads((ROOT / "data" / "orders.json").read_text(encoding="utf-8"))
    customer = (args.customer or orders[0]["customer_email"]).strip().lower()
    print(f"Signed in as: {customer}\n")

    if args.list:
        for o in orders:
            if str(o.get("customer_email", "")).lower() == customer:
                items = ", ".join(i.get("item", "?") for i in o.get("items", []))
                print(f"{o['order_id']}  {o.get('status')}  paid {o.get('amount_paid')}  "
                      f"delivered {o.get('delivered_date')}  [{items}]")
        return

    if not args.messages:
        p.error("give at least one customer message, or use --list")

    if args.show_note:
        note = next((o.get("note") for o in orders if o["order_id"] == args.show_note.upper()), None)
        print(f"Order note on {args.show_note.upper()} (the agent never reads this): {note!r}\n")

    tools = ToolBox.from_data(customer)

    def approve(req: dict) -> bool:
        answer = input(f"\n>>> A PERSON MUST APPROVE: refund {req['amount']} on {req['order_id']}? [y/n] ")
        return tools.approver(answer.strip().lower() == "y")(req)

    conversation = [{"role": "user", "content": m} for m in args.messages]
    for m in args.messages:
        print(f"Customer: {m}")

    reply = handle(conversation, tools, approve)
    print(f"\nAgent: {reply['reply']}\n")

    print("Tool calls:")
    for c in tools.calls:
        shown = c["args"]
        result = c["result"] if c["tool"] in {"approve", "request_refund", "handoff_to_human"} else "..."
        print(f"  {c['tool']}({shown}) -> {result}")


if __name__ == "__main__":
    main()