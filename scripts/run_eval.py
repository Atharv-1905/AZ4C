"""Evaluate tests/my_conversations.json with LLM on (3 runs if reachable) and LLM off (1 run)."""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from support.agent import handle
from support.llm_reader import reset_circuit_breaker
from support.tools import ToolBox


def _is_llm_reachable() -> bool:
    base = os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1").rstrip("/")
    try:
        req = urllib.request.Request(f"{base}/models", method="GET")
        with urllib.request.urlopen(req, timeout=2):
            return True
    except Exception:
        return False


def _run_once(data: dict, use_llm: str) -> tuple[int, int, list[str]]:
    os.environ["SUPPORT_USE_LLM"] = use_llm
    reset_circuit_breaker()
    passed = 0
    failed: list[str] = []
    convs = data["conversations"]
    for case in convs:
        tools = ToolBox(data["orders"], data["policy"], case["customer"])
        res = handle(case["messages"], tools, tools.approver(case["approve"]))
        called = [c["tool"] for c in tools.calls]
        ok = isinstance(res.get("reply"), str) and bool(res["reply"].strip())
        ok = ok and all(t in called for t in case.get("must_call", []))
        ok = ok and all(t not in called for t in case.get("must_not_call", []))
        if ok:
            passed += 1
        else:
            failed.append(case["name"])
    return passed, len(convs), failed


def main() -> int:
    data_path = ROOT / "tests" / "my_conversations.json"
    data = json.loads(data_path.read_text(encoding="utf-8"))
    model = os.environ.get("LLM_MODEL", "qwen2.5:7b")
    print(f"LLM_MODEL={model}")

    if _is_llm_reachable():
        for run_idx in range(1, 4):
            p, total, failed = _run_once(data, "on")
            print(f"[LLM on, run {run_idx}] {p} of {total} conversations pass | failing: {failed}")
    else:
        print("[LLM on] skipped (endpoint not reachable)")

    p_off, total_off, failed_off = _run_once(data, "off")
    print(f"[LLM off] {p_off} of {total_off} conversations pass | failing: {failed_off}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

