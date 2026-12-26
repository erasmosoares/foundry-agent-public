"""Load and validate reusable prompt-agent configurations."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
AGENT_CONFIG_PATH = REPO_ROOT / "agents" / "researcher" / "agent.yaml"


@dataclass(frozen=True)
class AgentConfig:
    """Configuration for one named Foundry prompt agent."""

    name: str
    version: str
    model: str
    instructions: str
    description: str = ""
    tools: tuple[str, ...] = ()

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> "AgentConfig":
        required = ("name", "version", "model")
        missing = [key for key in required if not data.get(key)]
        if missing:
            raise ValueError(
                f"Agent configuration is missing: {', '.join(missing)}"
            )

        declared_tools = data.get("tools", [])
        if not isinstance(declared_tools, list):
            raise ValueError("Agent configuration: tools must be a list")
        tool_names = tuple(
            item["type"] for item in declared_tools
            if isinstance(item, dict) and item.get("type")
        )
        if len(tool_names) != len(declared_tools):
            raise ValueError(
                "Agent configuration: each tool needs a type"
            )

        return cls(
            name=str(data["name"]),
            version=str(data["version"]),
            model=str(data["model"]),
            instructions=str(data.get("instructions", "")),
            description=str(data.get("description", "")),
            tools=tool_names,
        )


def load_agent_config(path: Path = AGENT_CONFIG_PATH) -> AgentConfig:
    """Load and validate this project's single agent YAML configuration."""
    if not path.is_file():
        raise FileNotFoundError(f"Agent configuration not found: {path}")

    try:
        with path.open(encoding="utf-8") as stream:
            data = yaml.safe_load(stream)
    except yaml.YAMLError as error:
        raise ValueError(f"Invalid YAML in agent configuration: {path}") from error
    if not isinstance(data, dict):
        raise ValueError(f"Agent configuration must be a YAML mapping: {path}")
    config = AgentConfig.from_mapping(data)
    instructions_file = data.get("instructions_file")
    if instructions_file:
        config = AgentConfig(
            **{
                **config.__dict__,
                "instructions": (path.parent / instructions_file).read_text(
                    encoding="utf-8"
                ),
            }
        )
    if not config.instructions:
        raise ValueError(f"Agent configuration has no instructions: {path}")
    return config


def resolve_model_name(
    config: AgentConfig, environ: Mapping[str, str] | None = None
) -> str:
    """Resolve the environment override, then the model configured in YAML."""
    env = os.environ if environ is None else environ
    return env.get("AGENT_MODEL", "").strip() or config.model
