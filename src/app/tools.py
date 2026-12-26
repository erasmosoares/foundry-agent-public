"""Configure the File Search tool for the prompt agent.

Reads the knowledge/vector-store.json manifest created by
python -m src.knowledge.ingestion and constructs the Responses API tool model.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from azure.ai.projects.models import FileSearchTool

from src.app.config import AgentConfig

REPO_ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = REPO_ROOT / "knowledge" / "vector-store.json"


def load_vector_store_id(manifest_path: Path = MANIFEST_PATH) -> str | None:
    """Return the configured vector store ID, preferring the environment."""
    configured_id = os.environ.get("FILE_SEARCH_VECTOR_STORE_ID", "").strip()
    if configured_id:
        return configured_id
    if not manifest_path.exists():
        return None
    with open(manifest_path, encoding="utf-8") as f:
        manifest = json.load(f)
    return manifest.get("vector_store_id")


def build_file_search_tool(vector_store_id: str | None) -> FileSearchTool | None:
    """Create a FileSearchTool for the vector store (None if no store exists)."""
    if not vector_store_id:
        return None
    return FileSearchTool(vector_store_ids=[vector_store_id])


def build_agent_tools(config: AgentConfig) -> list[FileSearchTool]:
    """Build the tools declared by an agent configuration."""
    tools: list[FileSearchTool] = []
    if "file_search" in config.tools:
        vector_store_id = load_vector_store_id()
        if not vector_store_id:
            raise ValueError(
                f"Agent '{config.name}' declares file_search, but no vector store ID "
                "is configured. Set FILE_SEARCH_VECTOR_STORE_ID or run "
                "python -m src.knowledge.ingestion."
            )
        tool = build_file_search_tool(vector_store_id)
        if tool is not None:
            tools.append(tool)
    unsupported = set(config.tools) - {"file_search"}
    if unsupported:
        raise ValueError(
            f"Unsupported tools for agent '{config.name}': {', '.join(sorted(unsupported))}"
        )
    return tools
