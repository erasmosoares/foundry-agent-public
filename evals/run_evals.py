"""Run the lightweight smoke evaluation against the deployed researcher agent."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.app.citations import extract_file_citations

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATASET = REPO_ROOT / "evals" / "datasets" / "smoke-cases.jsonl"


def load_cases(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as stream:
        cases = [json.loads(line) for line in stream if line.strip()]
    if not cases:
        raise ValueError(f"Evaluation dataset is empty: {path}")
    for case in cases:
        if not case.get("id") or not case.get("query"):
            raise ValueError("Each eval case needs non-empty 'id' and 'query'.")
    return cases


def evaluate_checks(
    answer: str,
    checks: list[str],
    *,
    citation_found: bool | None = None,
) -> dict[str, bool]:
    lowered = answer.lower()
    result: dict[str, bool] = {}
    for check in checks:
        if check == "non_empty":
            result[check] = bool(answer.strip())
        elif check == "has_citation":
            result[check] = (
                citation_found is True
                or "filecite" in answer
                or "【" in answer
            )
        elif check == "admit_unknown":
            markers = (
                "don't know",
                "do not know",
                "not in the knowledge",
                "not found in the provided documents",
                "not found in the documents",
                "not present in the documents",
                "not mentioned in",
                "do not mention",
                "don't mention",
                "couldn't find",
                "could not find",
                "no information about",
                "not enough information",
                "insufficient information",
                "can't determine",
                "cannot determine",
                "i don't have",
            )
            result[check] = any(marker in lowered for marker in markers)
        else:
            raise ValueError(f"Unsupported eval check: {check}")
    return result


def resolve_agent_name(environ: dict[str, str], configured_name: str) -> str:
    """Use an explicit saved name when set, otherwise the agent YAML name."""
    return environ.get("AGENT_NAME", "").strip() or configured_name


def run_case(response_client: Any, agent_name: str, case: dict[str, Any]) -> dict[str, Any]:
    expected_checks = case.get("checks", ["non_empty"])
    max_attempts = 2 if "has_citation" in expected_checks else 1

    for attempt in range(1, max_attempts + 1):
        conversation_id = response_client.conversations.create().id
        response = response_client.responses.create(
            conversation=conversation_id,
            input=case["query"],
            extra_body={
                "agent_reference": {"name": agent_name, "type": "agent_reference"}
            },
        )
        answer = response.output_text or ""
        citations = extract_file_citations(response)
        checks = evaluate_checks(
            answer,
            expected_checks,
            citation_found=bool(citations),
        )
        retry_for_missing_citation = (
            checks.get("has_citation") is False
            and all(
                passed
                for name, passed in checks.items()
                if name != "has_citation"
            )
        )
        if (
            all(checks.values())
            or attempt == max_attempts
            or not retry_for_missing_citation
        ):
            return {
                "id": case["id"],
                "query": case["query"],
                "answer": answer,
                "citations": citations,
                "checks": checks,
                "attempts": attempt,
                "passed": all(checks.values()),
            }

    raise RuntimeError(
        f"Evaluation case {case['id']} exhausted its attempts unexpectedly."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    from azure.ai.projects import AIProjectClient
    from azure.identity import DefaultAzureCredential
    from dotenv import load_dotenv
    from src.app.config import load_agent_config

    load_dotenv(REPO_ROOT / ".env")
    endpoint = os.environ.get("PROJECT_ENDPOINT", "").strip()
    agent_name = resolve_agent_name(os.environ, load_agent_config().name)
    if not endpoint:
        raise SystemExit("PROJECT_ENDPOINT is not set; configure it in .env.")

    cases = load_cases(args.dataset)
    credential = DefaultAzureCredential()
    try:
        client = AIProjectClient(endpoint=endpoint, credential=credential)
        try:
            with client.get_openai_client() as response_client:
                results = [run_case(response_client, agent_name, case) for case in cases]
        finally:
            client.close()
    finally:
        credential.close()

    report = {
        "agent": agent_name,
        "dataset": str(args.dataset),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "passed": all(item["passed"] for item in results),
        "results": results,
    }
    output = args.output or REPO_ROOT / "evals" / "results" / f"smoke-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for item in results:
        status = "PASS" if item["passed"] else "FAIL"
        attempts = item.get("attempts", 1)
        print(f"{status} {item['id']}: {item['checks']} (attempts={attempts})")
    print(f"Results saved to {output}")
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
