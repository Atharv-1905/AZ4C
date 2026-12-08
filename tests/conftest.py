"""Test configuration: keep default pytest runs fast and deterministic unless SUPPORT_LIVE_LLM=1."""
import os

import pytest


@pytest.fixture(autouse=True)
def _default_llm_off(monkeypatch):
    if os.environ.get("SUPPORT_LIVE_LLM") != "1":
        monkeypatch.setenv("SUPPORT_USE_LLM", "off")
    else:
        monkeypatch.setenv("SUPPORT_USE_LLM", "on")
