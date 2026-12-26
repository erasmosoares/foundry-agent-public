"""Interactive terminal chat adapter for a FoundryAgent."""

from __future__ import annotations

from src.app.runtime import FoundryAgent


def run_chat(agent: FoundryAgent, *, stream: bool = False) -> None:
    conversation_id = agent.create_conversation()
    print(f"Chat started with '{agent.name}' (type 'exit' to end).")
    while True:
        try:
            user_input = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            return

        if user_input.lower() in {"exit", "quit"}:
            print("Goodbye!")
            return
        if user_input:
            if stream:
                print("\nAssistant: ", end="", flush=True)
                agent.respond(conversation_id, user_input, stream=True)
            else:
                print(f"\nAssistant: {agent.respond(conversation_id, user_input)}")
