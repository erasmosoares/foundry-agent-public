"""Tests for the agent configuration (no Azure required).

Run with: pytest -q
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.app.config import load_agent_config, resolve_model_name

ALLOWED_MODELS = {"gpt-4o-mini", "gpt-4.1-mini", "gpt-5-mini"}

SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")


def load_default_agent():
    return load_agent_config()


def test_required_keys_present():
    config = load_default_agent()
    for key in ("name", "version", "model", "instructions"):
        assert getattr(config, key)


def test_version_is_semver():
    config = load_default_agent()
    assert SEMVER_RE.match(config.version), (
        f"version '{config.version}' is not semantic versioning (example: 1.0.0)"
    )


def test_model_is_allowed():
    config = load_default_agent()
    assert config.model in ALLOWED_MODELS, (
        f"model '{config.model}' is not in the allowed list: {sorted(ALLOWED_MODELS)}"
    )


def test_model_deployment_can_be_overridden_by_environment(monkeypatch):
    monkeypatch.setenv("AGENT_MODEL", "custom-deployment")

    assert resolve_model_name(load_default_agent()) == "custom-deployment"


def test_empty_model_override_uses_agent_yaml_default(monkeypatch):
    monkeypatch.setenv("AGENT_MODEL", " ")

    assert resolve_model_name(load_default_agent()) == "gpt-4.1-mini"


def test_file_search_tool_declared():
    config = load_default_agent()
    assert "file_search" in config.tools, (
        "default.yaml must declare the file_search tool (knowledge base)"
    )


def test_instructions_require_grounding():
    config = load_default_agent()
    instructions = config.instructions.lower()
    assert "knowledge base" in instructions
    assert "vector store" in instructions
    assert "don't know" in instructions
    assert "file_search" in instructions
