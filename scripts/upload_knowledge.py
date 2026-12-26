"""Upload local knowledge documents to the project's private Azure Blob container."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "knowledge" / "data"
SUPPORTED_EXTENSIONS = {".pdf", ".md", ".txt", ".docx", ".html"}
CONTAINER_NAME = "knowledge-source"


def az(args: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["az", *args],
        check=False,
        capture_output=True,
        text=True,
    )
    if check and result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(detail or f"Azure CLI command failed: az {' '.join(args)}")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Upload knowledge/data documents to the project's Azure Blob source."
    )
    parser.add_argument(
        "--subscription",
        help="Azure subscription name or ID (defaults to the current az account).",
    )
    parser.add_argument(
        "--storage-account",
        help="Use this Storage Account name instead of discovering it automatically.",
    )
    parser.add_argument(
        "--storage-prefix",
        help="Fallback name prefix when the account has not received its Terraform tags yet.",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Skip the confirmation prompt before assigning a role or uploading files.",
    )
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    resource_group = os.getenv("FOUNDRY_RESOURCE_GROUP", "").strip()
    project_name = os.getenv("PROJECT_NAME", "foundry-agent").strip()
    environment = os.getenv("ENVIRONMENT", "dev").strip()
    storage_prefix = args.storage_prefix or f"knowledgestore{environment}"
    if not resource_group:
        print("FOUNDRY_RESOURCE_GROUP is missing; set it in .env.", file=sys.stderr)
        return 1

    if not shutil_which("az"):
        print("Azure CLI ('az') is required. Install it, then run 'az login'.", file=sys.stderr)
        return 1

    try:
        account_result = az(["account", "show", "--output", "json"], check=False)
        if account_result.returncode:
            print("No Azure CLI session found; starting 'az login'.")
            az(["login", "--output", "none"])
        if args.subscription:
            az(["account", "set", "--subscription", args.subscription])

        account = json.loads(az(["account", "show", "--output", "json"]).stdout)
        subscription_id = account["id"]
        if args.storage_account:
            storage_account = args.storage_account
            account_check = az(
                [
                    "storage",
                    "account",
                    "show",
                    "--name",
                    storage_account,
                    "--resource-group",
                    resource_group,
                    "--output",
                    "json",
                ],
                check=False,
            )
            if account_check.returncode:
                raise RuntimeError(
                    f"Storage Account '{storage_account}' was not found in application "
                    f"resource group '{resource_group}'. Do not use the Terraform state "
                    "account (its name starts with 'tfstate'). Find the knowledge "
                    f"account in this resource group; its default name starts with '{storage_prefix}'."
                )
        else:
            accounts = json.loads(
                az(
                    [
                        "storage",
                        "account",
                        "list",
                        "--resource-group",
                        resource_group,
                        "--output",
                        "json",
                    ]
                ).stdout
            )
            tagged_matches = [
                item
                for item in accounts
                if (item.get("tags") or {}).get("project") == project_name
                and (item.get("tags") or {}).get("purpose") == "knowledge-source"
            ]
            if tagged_matches:
                matches = tagged_matches
            else:
                # Existing accounts may predate the project/purpose tags. The
                # configured Terraform prefix still identifies the account.
                matches = [
                    item
                    for item in accounts
                    if item.get("name", "").startswith(storage_prefix)
                ]
            if len(matches) != 1:
                raise RuntimeError(
                    f"Expected one knowledge Storage Account in resource group "
                    f"'{resource_group}', found {len(matches)}. Confirm Deploy dev has "
                    "completed and the selected Azure subscription is correct. If you "
                    "customized the Terraform prefix, pass --storage-prefix; you can "
                    "also specify --storage-account explicitly."
                )
            storage_account = matches[0]["name"]

        user_result = az(["ad", "signed-in-user", "show", "--query", "id", "-o", "tsv"], check=False)
        if user_result.returncode:
            raise RuntimeError(
                "Could not identify the signed-in Entra user. Run 'az login' with a user account."
            )
        user_object_id = user_result.stdout.strip()
        scope = (
            f"/subscriptions/{subscription_id}/resourceGroups/{resource_group}"
            f"/providers/Microsoft.Storage/storageAccounts/{storage_account}"
            f"/blobServices/default/containers/{CONTAINER_NAME}"
        )

        files = sorted(
            path
            for path in DATA_DIR.rglob("*")
            if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
        )
        if not files:
            raise RuntimeError(
                f"No supported documents found in {DATA_DIR}. Add a PDF, Markdown, "
                "text, DOCX, or HTML file first."
            )

        print(f"Subscription: {account.get('name')} ({subscription_id})")
        print(f"Resource group: {resource_group}")
        print(f"Storage Account: {storage_account}")
        print(f"Container: {CONTAINER_NAME}")
        print(f"Documents to upload: {len(files)}")
        if not args.yes and input("Create the Blob role if needed and upload these files? [y/N] ").strip().lower() not in {"y", "yes"}:
            print("Upload cancelled.")
            return 0

        role_result = az(
            [
                "role",
                "assignment",
                "list",
                "--scope",
                scope,
                "--assignee",
                user_object_id,
                "--output",
                "json",
            ]
        )
        assignments = json.loads(role_result.stdout)
        has_contributor = any(
            assignment.get("roleDefinitionName") == "Storage Blob Data Contributor"
            for assignment in assignments
        )
        if not has_contributor:
            az(
                [
                    "role",
                    "assignment",
                    "create",
                    "--role",
                    "Storage Blob Data Contributor",
                    "--assignee-object-id",
                    user_object_id,
                    "--assignee-principal-type",
                    "User",
                    "--scope",
                    scope,
                    "--output",
                    "none",
                ]
            )
            print("Granted Storage Blob Data Contributor on the source container.")

        for path in files:
            upload = [
                "storage",
                "blob",
                "upload",
                "--account-name",
                storage_account,
                "--container-name",
                CONTAINER_NAME,
                "--name",
                path.relative_to(DATA_DIR).as_posix(),
                "--file",
                str(path),
                "--auth-mode",
                "login",
                "--overwrite",
                "true",
                "--only-show-errors",
            ]
            for attempt in range(1, 21):
                result = az(upload, check=False)
                if result.returncode == 0:
                    print(f"Uploaded {path.relative_to(DATA_DIR).as_posix()}")
                    break

                detail = result.stderr.strip() or result.stdout.strip()
                authorization_error = any(
                    marker in detail.lower()
                    for marker in (
                        "required permissions",
                        "authorizationpermissionmismatch",
                        "authorizationfailure",
                        "authenticationfailed",
                    )
                )
                if not authorization_error or attempt == 20:
                    raise RuntimeError(
                        "Blob upload failed. If access was just granted, Azure RBAC can "
                        "take up to 10 minutes to propagate. Refresh the Azure CLI session "
                        "with 'az logout' followed by 'az login', verify the role scope, "
                        f"and rerun the script. Azure CLI said: {detail}"
                    )

                print(
                    f"Blob access is not active yet; retrying in 30 seconds "
                    f"({attempt}/20)."
                )
                time.sleep(30)

        print(f"Uploaded {len(files)} supported document(s) to {storage_account}/{CONTAINER_NAME}.")
        print("Next: run Actions → Ingest knowledge in GitHub.")
        return 0
    except (KeyError, json.JSONDecodeError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"Upload failed: {error}", file=sys.stderr)
        return 1


def shutil_which(command: str) -> str | None:
    """Locate an executable without adding a dependency on shell commands."""
    from shutil import which

    return which(command)


if __name__ == "__main__":
    raise SystemExit(main())
