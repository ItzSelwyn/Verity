"""
conftest.py — Pytest global fixtures for Verity backend test suite.

Isolates automated tests from developer `.env` external LLM keys so unit,
benchmark, and integration tests run deterministically offline unless a test
explicitly injects or overrides an LLM client.
"""

import pytest
from app.core import config


@pytest.fixture(scope="session", autouse=True)
def isolate_llm_env_for_tests():
    """Force local deterministic judges across the entire pytest session."""
    mp = pytest.MonkeyPatch()
    mp.setattr(config, "LLM_PROVIDER", "local")
    mp.setattr(config, "OPENAI_API_KEY", "")
    mp.setattr(config, "GEMINI_API_KEY", "")
    try:
        yield
    finally:
        mp.undo()
