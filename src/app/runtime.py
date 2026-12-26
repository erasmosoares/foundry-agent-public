"""Reusable Foundry prompt-agent lifecycle and Responses API operations."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from azure.ai.projects import AIProjectClient
from azure.ai.projects.models import PromptAgentDefinition

from src.app.citations import (
    citation_filename,
    extract_file_citations,
    format_citation_footer,
)
from src.app.config import AgentConfig
from src.app.tools import build_agent_tools


class FoundryAgent:
    """Operate one configured Foundry agent using injected SDK clients."""

    def __init__(
        self,
        project_client: AIProjectClient,
        response_client: Any,
        config: AgentConfig,
        model_name: str,
    ) -> None:
        self._project_client = project_client
        self._response_client = response_client
        self.config = config
        self.model_name = model_name
        self.name = config.name

    def deploy(self):
        """Create a new immutable version of this configured agent."""
        version = self._project_client.agents.create_version(
            agent_name=self.config.name,
            definition=PromptAgentDefinition(
                model=self.model_name,
                instructions=self.config.instructions,
                tools=build_agent_tools(self.config),
            ),
            description=self.config.description,
            metadata={
                "definition_version": self.config.version,
                "deployed_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        self.name = version.name
        return version

    def use_existing(self, name: str | None = None):
        """Select an already saved agent by name for chat sessions."""
        agent = self._project_client.agents.get(name or self.config.name)
        self.name = agent.name
        return agent

    def create_conversation(self) -> str:
        return self._response_client.conversations.create().id

    def respond(
        self, conversation_id: str, message: str, *, stream: bool = False
    ) -> str:
        """Send one turn, optionally printing generated text as it arrives."""
        if stream:
            response_stream = self._response_client.responses.create(
                conversation=conversation_id,
                input=message,
                stream=True,
                extra_body={
                    "agent_reference": {"name": self.name, "type": "agent_reference"}
                },
            )
            chunks: list[str] = []
            citations: list[str] = []
            for event in response_stream:
                if getattr(event, "type", None) == "response.output_text.delta":
                    delta = getattr(event, "delta", "")
                    if delta:
                        print(delta, end="", flush=True)
                        chunks.append(delta)
                elif (
                    getattr(event, "type", None)
                    == "response.output_text.annotation.added"
                ):
                    annotation = getattr(event, "annotation", None)
                    filename = citation_filename(annotation)
                    if filename:
                        citations.append(filename)
            print()
            answer = "".join(chunks) or "(no assistant response)"
            footer = format_citation_footer(list(dict.fromkeys(citations)))
            if footer:
                print(footer)
                answer = f"{answer}\n\n{footer}"
            return answer

        response = self._response_client.responses.create(
            conversation=conversation_id,
            input=message,
            extra_body={
                "agent_reference": {"name": self.name, "type": "agent_reference"}
            },
        )
        answer = response.output_text or "(no assistant response)"
        footer = format_citation_footer(extract_file_citations(response))
        return f"{answer}\n\n{footer}" if footer else answer
