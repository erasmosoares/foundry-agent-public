from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from evals.run_evals import evaluate_checks, load_cases, resolve_agent_name


def test_smoke_dataset_has_cases():
    cases = load_cases(Path(__file__).resolve().parents[1] / "evals/datasets/smoke-cases.jsonl")
    assert {case["id"] for case in cases} == {"answer-from-knowledge", "unknown-answer"}


def test_checks_detect_citation_and_unknown_answer():
    assert evaluate_checks("I don't know. fileciteturn0file0", ["non_empty", "has_citation", "admit_unknown"]) == {
        "non_empty": True,
        "has_citation": True,
        "admit_unknown": True,
    }


def test_checks_fail_when_answer_omits_citation():
    assert evaluate_checks("The answer is 42.", ["has_citation"]) == {"has_citation": False}


def test_agent_name_uses_configured_name_when_environment_value_is_empty():
    assert resolve_agent_name({"AGENT_NAME": " "}, "researcher") == "researcher"


def test_unknown_check_accepts_not_found_in_documents_wording():
    assert evaluate_checks(
        "The answer is not found in the provided documents.", ["admit_unknown"]
    ) == {"admit_unknown": True}
