"""Command-line entry point for deploying and chatting with Foundry agents."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from azure.ai.projects import AIProjectClient
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

from src.app.chat import run_chat
from src.app.config import load_agent_config, resolve_model_name
from src.app.runtime import FoundryAgent

REPO_ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--deploy-only",
        action="store_true",
        help="Create a new saved agent version without starting chat.",
    )
    args = parser.parse_args()

    load_dotenv(REPO_ROOT / ".env")
    endpoint = os.environ.get("PROJECT_ENDPOINT", "").strip()
    if not endpoint:
        raise SystemExit("PROJECT_ENDPOINT is not set; copy .env.example to .env.")

    try:
        config = load_agent_config()
    except (FileNotFoundError, ValueError) as error:
        raise SystemExit(str(error)) from error

    legacy_agent_id = os.environ.get("AGENT_ID", "").strip()
    if legacy_agent_id and not os.environ.get("AGENT_NAME", "").strip():
        raise SystemExit(
            "AGENT_ID is not used with the Responses API. Set AGENT_NAME to the "
            "saved Foundry agent name instead."
        )

    credential = DefaultAzureCredential()
    client = AIProjectClient(endpoint=endpoint, credential=credential)
    try:
        with client, client.get_openai_client() as response_client:
            agent = FoundryAgent(
                project_client=client,
                response_client=response_client,
                config=config,
                model_name=resolve_model_name(config),
            )
            existing_name = os.environ.get("AGENT_NAME", "").strip()
            if existing_name:
                remote = agent.use_existing(existing_name)
                print(f"Reusing saved agent: {remote.name}")
            else:
                remote = agent.deploy()
                print(f"Agent version created: {remote.name} version {remote.version}")

            if not args.deploy_only:
                stream = os.environ.get("STREAM_RESPONSES", "").strip().lower() in {
                    "1", "true", "yes", "on"
                }
                run_chat(agent, stream=stream)
    finally:
        credential.close()


if __name__ == "__main__":
    main()
