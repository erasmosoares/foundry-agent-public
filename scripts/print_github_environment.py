"""Prepare GitHub Actions environment settings for the selected project environment."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.app.config import load_agent_config  # noqa: E402


def terraform_output(name: str) -> str:
    result = subprocess.run(
        ["terraform", "-chdir=infra/bootstrap", "output", "-raw", name],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def terraform_json_output(name: str) -> dict[str, dict[str, str]]:
    result = subprocess.run(
        ["terraform", "-chdir=infra/bootstrap", "output", "-json", name],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


def ensure_workflow_opt_in(repository: str) -> None:
    """Initialize the shared switch without resetting an existing choice."""
    name = "ENABLE_AZURE_WORKFLOWS"
    endpoint = f"repos/{repository}/actions/variables"
    names = subprocess.run(
        ["gh", "api", endpoint, "--paginate", "--jq", ".variables[].name"],
        cwd=ROOT, check=True, capture_output=True, text=True,
    ).stdout.splitlines()
    if name in (item.upper() for item in names):
        print(f"Repository variable {name} already exists and was left unchanged.")
        return

    # POST only creates. A concurrent setup cannot overwrite another run's value.
    subprocess.run(
        ["gh", "api", endpoint, "--method", "POST", "-f", f"name={name}", "-f", "value=false"],
        cwd=ROOT, check=True, capture_output=True, text=True,
    )
    print(f"Created repository variable {name}=false.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--environment", choices=("dev", "prod"), required=True)
    parser.add_argument(
        "--set-github",
        action="store_true",
        help="Write environment settings and create ENABLE_AZURE_WORKFLOWS=false if absent.",
    )
    args = parser.parse_args()

    try:
        environment_values = terraform_json_output("environment_resources")[args.environment]
        env = {key: value or "" for key, value in dotenv_values(ROOT / ".env").items()}
        agent_model = env.get("AGENT_MODEL", "").strip() or load_agent_config().model

        values = {
            "AZURE_CLIENT_ID": environment_values["azure_client_id"],
            "AZURE_TENANT_ID": terraform_output("azure_tenant_id"),
            "AZURE_SUBSCRIPTION_ID": terraform_output("azure_subscription_id"),
            "AZURE_PRINCIPAL_ID": environment_values["azure_principal_id"],
            "TF_STATE_RESOURCE_GROUP": terraform_output("tf_state_resource_group"),
            "TF_STATE_STORAGE_ACCOUNT": terraform_output("tf_state_storage_account"),
            "TF_STATE_CONTAINER": terraform_output("tf_state_container"),
            "PROJECT_NAME": terraform_output("project_name"),
            "FOUNDRY_RESOURCE_GROUP": environment_values["resource_group"],
            "FOUNDRY_ACCOUNT_NAME": environment_values["foundry_account"],
            "FOUNDRY_PROJECT_NAME": environment_values["foundry_project"],
            "AGENT_MODEL": agent_model,
            # A vector store belongs to exactly one Foundry environment. Keep it
            # blank here so a local dev manifest can never be copied into prod.
            "FILE_SEARCH_VECTOR_STORE_ID": "",
        }
    except (KeyError, OSError, subprocess.CalledProcessError, json.JSONDecodeError) as error:
        print(
            "Could not read bootstrap outputs. Complete `terraform -chdir=infra/bootstrap apply` first.",
            file=sys.stderr,
        )
        if isinstance(error, subprocess.CalledProcessError) and error.stderr:
            print(error.stderr.strip(), file=sys.stderr)
        return 1

    if args.set_github:
        if not shutil.which("gh"):
            print("GitHub CLI ('gh') is required. Install it and run 'gh auth login'.", file=sys.stderr)
            return 1
        try:
            subprocess.run(["gh", "auth", "status"], cwd=ROOT, check=True)
            repository = subprocess.run(
                ["gh", "repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"],
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
            ensure_workflow_opt_in(repository)
            for key, value in values.items():
                if key == "FILE_SEARCH_VECTOR_STORE_ID":
                    continue
                subprocess.run(
                    [
                        "gh",
                        "secret" if key.startswith("AZURE_") else "variable",
                        "set",
                        key,
                        "--repo",
                        repository,
                        "--env",
                        args.environment,
                        *([] if key.startswith("AZURE_") else ["--body", value]),
                    ],
                    input=value if key.startswith("AZURE_") else None,
                    cwd=ROOT,
                    check=True,
                    capture_output=True,
                    text=True,
                )
        except subprocess.CalledProcessError as error:
            detail = error.stderr.strip() if error.stderr else str(error)
            print(f"Could not configure GitHub settings: {detail}", file=sys.stderr)
            return 1

        print(f"Set {len(values) - 1} settings in GitHub Environment '{args.environment}' for {repository}.")
        print("FILE_SEARCH_VECTOR_STORE_ID was left unchanged; configure it only to adopt an existing store.")
    else:
        print("Repository variable: create ENABLE_AZURE_WORKFLOWS=false only if missing.")
        print(
            f"Copy these values into GitHub → Settings → Environments → {args.environment} → Secrets (AZURE_*) or Variables (other settings):\n"
        )
        for key, value in values.items():
            print(f"{key}={value}")
        print(
            "\nLeave FILE_SEARCH_VECTOR_STORE_ID blank for a new environment. "
            "Only set it when intentionally adopting a vector store already in this same environment."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
