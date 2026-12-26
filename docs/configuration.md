# Configuration reference

[Walkthrough](../README.md#prerequisites) · [Troubleshooting](troubleshooting.md) · [Security](security.md)

Start with the target environment. The uploader reads local settings, GitHub
Actions reads Environment variables, and Terraform tracks resources in state.
Editing `.env` alone does not change a deployment.

## Bootstrap inputs

Copy [terraform.tfvars.example](../infra/bootstrap/terraform.tfvars.example)
to `infra/bootstrap/terraform.tfvars`. Replace the sample owner, repository
and numeric IDs with [your repository values](../README.md#2-configure-and-apply-the-bootstrap).

| Input | Source or example |
|---|---|
| `subscription_id` | Output of `az account show --query id -o tsv` |
| `github_owner`, `github_repository` | Owner and repository from the GitHub URL |
| `github_owner_id`, `github_repository_id` | Numeric IDs from the GitHub API |
| `project_name` | Shared base name, e.g. `foundry-agent` |
| `location` | Default `canadaeast`. Check both models before applying. |
| `state_storage_account_prefix` | Default `tfstate`. Bootstrap adds a random suffix. |

## GitHub Environments

Use Environment secrets for all four `AZURE_*` IDs and Environment variables
for other settings. The helper writes both types. With `--set-github`, the helper also creates
the repository variable `ENABLE_AZURE_WORKFLOWS=false` if missing. Both environments
share this switch. Repeated runs preserve its current value.
At repository level,
`ENABLE_AZURE_WORKFLOWS` must equal `true` for deployment and ingestion.
Configure protection rules before enabling it.

Create `dev` and `prod` first. From the repository root, preview the generated
values with `python scripts/print_github_environment.py --environment dev`.
Repeat for prod. Use [step 3](../README.md#3-configure-github-environments-and-variables)
to write them. Keep the output out of public logs.

| Variable | Where the value comes from |
|---|---|
| `AZURE_CLIENT_ID` | Application client ID for this environment |
| `AZURE_PRINCIPAL_ID` | Service principal object ID used for role assignments |
| `AZURE_SUBSCRIPTION_ID`, `AZURE_TENANT_ID` | Subscription and tenant from bootstrap |
| `TF_STATE_RESOURCE_GROUP`, `TF_STATE_STORAGE_ACCOUNT`, `TF_STATE_CONTAINER` | Shared backend outputs |
| `PROJECT_NAME` | Bootstrap base name used in the state key |
| `FOUNDRY_RESOURCE_GROUP`, `FOUNDRY_ACCOUNT_NAME`, `FOUNDRY_PROJECT_NAME` | Environment-specific bootstrap outputs |
| `AGENT_MODEL` | Model deployment name, normally `gpt-4.1-mini` |
| `FILE_SEARCH_VECTOR_STORE_ID` | Optional existing store in this project. The helper leaves it unchanged. |

## Local settings

Copy [.env.example](../.env.example) once. For a default dev deployment, use
the names below and replace both placeholders before running chat.

```dotenv
PROJECT_NAME=foundry-agent
ENVIRONMENT=dev
FOUNDRY_RESOURCE_GROUP=rg-foundry-agent-dev
FOUNDRY_ACCOUNT_NAME=foundry-agent-dev-account
FOUNDRY_PROJECT_NAME=foundry-agent-dev-project
PROJECT_ENDPOINT=<project endpoint from Foundry>
FILE_SEARCH_VECTOR_STORE_ID=<ID from the matching ingestion summary>
```

- **Upload** uses the Azure CLI subscription, resource group, project name
  and environment. Check the destination printed before confirming.
- **Chat** needs the project endpoint. If the store ID is blank, the app can
  read `knowledge/vector-store.json`. Check its project before switching environments.
- **Optional overrides** include `AGENT_NAME` to reuse a saved agent,
  `AGENT_MODEL` to override [agent.yaml](../agents/researcher/agent.yaml),
  and `STREAM_RESPONSES=true` for streaming output.

When switching to prod, change the resource names, endpoint and store ID
together. Clear any dev-only overrides from your shell and local settings.
