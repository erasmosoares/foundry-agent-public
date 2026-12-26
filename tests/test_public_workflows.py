from pathlib import Path
from unittest.mock import patch

import yaml

from scripts import print_github_environment as setup


def test_helper_sends_azure_ids_to_secret_stdin_only():
    outputs = {key: "example" for key in (
        "azure_client_id", "azure_principal_id", "resource_group",
        "foundry_account", "foundry_project",
    )}
    with (
        patch("sys.argv", ["helper", "--environment", "dev", "--set-github"]),
        patch.object(setup, "terraform_json_output", return_value={"dev": outputs}),
        patch.object(setup, "terraform_output", return_value="example"),
        patch.object(setup, "dotenv_values", return_value={}),
        patch.object(setup.shutil, "which", return_value="gh"),
        patch.object(setup.subprocess, "run") as run,
    ):
        run.return_value.stdout = "example/repository"
        assert setup.main() == 0
    secrets = set()
    for call in run.call_args_list:
        command = call.args[0]
        if command[1] in ("secret", "variable"):
            key = command[3]
            assert key != "FILE_SEARCH_VECTOR_STORE_ID"
            if key.startswith("AZURE_"):
                assert command[1] == "secret"
                assert "example" not in command and call.kwargs["input"] == "example"
                secrets.add(key)
            else:
                assert command[1] == "variable"
    assert secrets == {"AZURE_CLIENT_ID", "AZURE_TENANT_ID",
                       "AZURE_PRINCIPAL_ID", "AZURE_SUBSCRIPTION_ID"}


def test_azure_jobs_require_repository_opt_in():
    workflows = Path(__file__).resolve().parents[1] / ".github" / "workflows"
    for name, job in [("deploy", "deploy"), ("deploy-prod", "verify-promotion"),
                      ("deploy-environment", "deploy"), ("ingest-knowledge", "ingest")]:
        source = (workflows / f"{name}.yml").read_text()
        assert "vars.AZURE_" not in source
        condition = yaml.safe_load(source)["jobs"][job]["if"]
        assert "vars.ENABLE_AZURE_WORKFLOWS == 'true'" in condition
        assert "main" in condition


def test_missing_workflow_switch_is_created_at_repository_scope():
    with patch.object(setup.subprocess, "run") as run:
        run.return_value.stdout = "OTHER_SETTING\n"
        setup.ensure_workflow_opt_in("example/repository")
    lookup, create = [call.args[0] for call in run.call_args_list]
    assert "--paginate" in lookup
    assert create == [
        "gh", "api", "repos/example/repository/actions/variables", "--method", "POST",
        "-f", "name=ENABLE_AZURE_WORKFLOWS", "-f", "value=false",
    ]


def test_existing_workflow_switch_is_never_written():
    with patch.object(setup.subprocess, "run") as run:
        run.return_value.stdout = "OTHER_SETTING\nENABLE_AZURE_WORKFLOWS\n"
        setup.ensure_workflow_opt_in("example/repository")
    run.assert_called_once()
    assert "--paginate" in run.call_args.args[0]
