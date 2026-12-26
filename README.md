# foundry-agent

[![CI](docs/images/workflow-ci.svg)](.github/workflows/ci.yml)
[![Deploy dev](docs/images/workflow-deploy.svg)](.github/workflows/deploy.yml)
[![Deploy prod](docs/images/workflow-deploy-prod.svg)](.github/workflows/deploy-prod.yml)
[![Ingest knowledge](docs/images/workflow-ingest-knowledge.svg)](.github/workflows/ingest-knowledge.yml)

A single Python Microsoft Foundry researcher agent using Foundry File Search.
This tutorial deploys isolated `dev` and `prod` environments with Terraform and
GitHub Actions. It uses Azure Blob Storage as the document source and a separate
File Search vector store per environment. It does not use Foundry IQ, Azure AI
Search, Blob retrieval, or Document Intelligence.

![Upload documents to Blob Storage, run ingestion, ask the agent a question, and review file citations.](docs/images/document-flow.svg)

**Start here** · [Quick start](#quick-start) · [Full walkthrough](#full-walkthrough) · [Deployment checklist](#deployment-checklist) · [Troubleshooting](docs/troubleshooting.md)

**Reference** · [Architecture](docs/architecture.md) · [Configuration](docs/configuration.md) · [Security](docs/security.md) · [Costs and quotas](docs/costs-and-quotas.md) · [FAQ](#faq)

**Azure deployments are off by default.** CI can run without an Azure account.
For cloud deployment, follow the [publication and access checklist](SECURITY.md)
and configure the repository variable `ENABLE_AZURE_WORKFLOWS=true` only after setup.

CI validates each change. Once enabled, a successful push to `main` deploys `dev`. Production
is a manual promotion of the same commit after CI and `dev` deployment succeed.
If the GitHub plan supports required reviewers for this repository and the rule
is configured, GitHub pauses production jobs for approval before Azure
authentication. Without that protection rule, production jobs run without an
approval pause.

## Contents

[Architecture and names](#architecture-and-names) · [Prerequisites](#prerequisites)

1. [Prepare Azure and Python](#1-select-the-azure-subscription-and-prepare-local-settings)
2. [Bootstrap Terraform](#2-configure-and-apply-the-bootstrap)
3. [Configure GitHub Environments](#3-configure-github-environments-and-variables)
4. [Deploy dev](#4-run-ci-and-deploy-dev)
5. [Upload documents](#5-upload-source-documents)
6. [Ingest into File Search](#6-ingest-documents-into-file-search)
7. [Promote to prod](#7-promote-a-tested-commit-to-prod)

[Local chat and evaluations](#local-agent-and-evaluations) · [Cleanup](#destroy-an-environment-or-the-entire-setup) · [Repository layout](#repository-layout)

## Quick start

For a new deployment, work from the repository root with the [prerequisites](#prerequisites)
installed. Check [model quota](docs/costs-and-quotas.md) first. If dev is already
running, skip bootstrap and go to [local chat](#local-agent-and-evaluations).

```bash
az login
az account set --subscription "<subscription-name-or-id>"
gh auth login
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
cp -n .env.example .env
cp -n infra/bootstrap/terraform.tfvars.example infra/bootstrap/terraform.tfvars
```

1. Fill in [your subscription and repository IDs](#2-configure-and-apply-the-bootstrap)
   in `infra/bootstrap/terraform.tfvars`. Create the GitHub Environments
   [dev and prod](#3-configure-github-environments-and-variables) and set production protection rules.
2. Run the commands below. Review the proposed resources before confirming
   the apply. Keep the resulting local bootstrap state private.

```bash
terraform -chdir=infra/bootstrap init
terraform -chdir=infra/bootstrap apply
python scripts/print_github_environment.py --environment dev --set-github
python scripts/print_github_environment.py --environment prod --set-github
```

3. Set the GitHub Actions repository variable `ENABLE_AZURE_WORKFLOWS` to `true`. Push or merge to `main`. Wait for **CI** and **Deploy dev** on the same commit.
   The first deploy can skip agent publication until a vector store exists.
4. Match [.env](docs/configuration.md) to dev, place a sample document in
   `knowledge/data/`, and run `python scripts/upload_knowledge.py`.
5. Run **Actions → Ingest knowledge** for `dev`. Copy the summary’s store ID
   and the Foundry project endpoint into `.env`. Run `python -m src.app.main`,
   ask about a fact from the document and verify the citation. Enter `exit`,
   then run `python -m evals.run_evals`.
6. When ready, [promote the verified commit](#7-promote-a-tested-commit-to-prod).
   Upload and ingest production documents separately.

## Deployment checklist

- [ ] Confirm the Azure subscription, region and available model capacity.
- [ ] Back up bootstrap state and check both GitHub Environments.
- [ ] Verify CI and dev deployment succeeded for the same commit.
- [ ] Check the ingestion summary, a cited answer and the smoke evaluation results.
- [ ] Before promotion, check prod approval rules and remaining quota.
- [ ] After promotion, verify the prod source, ingestion and citations independently.

## Architecture and names

Set one base name, `foundry-agent`. Terraform combines it with the environment
to derive names:

| Resource | `dev` | `prod` |
|---|---|---|
| Application resource group | `rg-foundry-agent-dev` | `rg-foundry-agent-prod` |
| Foundry account | `foundry-agent-dev-account` | `foundry-agent-prod-account` |
| Foundry project | `foundry-agent-dev-project` | `foundry-agent-prod-project` |
| Knowledge Storage Account | `knowledgestoredev` + 6-character suffix | `knowledgestoreprod` + 6-character suffix |
| Source/manifest containers | `knowledge-source`, `knowledge-manifest` | `knowledge-source`, `knowledge-manifest` |
| Terraform state blob | `foundry-agent-dev.tfstate` | `foundry-agent-prod.tfstate` |

Foundry account names must be globally available. If Azure reports a naming
conflict, choose another lowercase `project_name` before running bootstrap and
use the same value in both GitHub Environments.

The state resource group, state Storage Account, and state container are shared
bootstrap resources. Their container holds a separate Terraform state blob for
each environment. Each environment has its own GitHub OIDC application and
service principal. Both have contributor access to the shared state container.
See [state access](docs/security.md#terraform-state) before using this layout in production.
The Blob names can match because the containers live in different accounts.

## Full walkthrough

### Prerequisites

- Azure subscription where the selected Foundry models are available in
  `canadaeast` (or change `location` in the bootstrap configuration).
- Azure CLI, Terraform 1.9 or later, Python 3.11 or later, and GitHub CLI for
  the production promotion check.
- Permission in Azure to create resource groups, Foundry resources, Entra
  applications, and role assignments.
- A GitHub repository with Actions enabled.

## 1. Select the Azure subscription and prepare local settings

Run commands from the repository root:

```bash
az login
az account list --output table
az account set --subscription "<subscription-name-or-id>"
az account show --query id --output tsv

python3 -m venv .venv
source .venv/bin/activate        # PowerShell: .venv\\Scripts\\Activate.ps1
python -m pip install -r requirements-dev.txt
cp .env.example .env
```

<details open>
<summary>See a successful Python dependency install</summary>

![pip installs the project dependencies and reports success.](docs/images/install-dependencies.gif)

</details>

The bootstrap and local Terraform commands use your Azure CLI identity. The
bootstrap grants that user `Storage Blob Data Contributor` on the state
container, so local Terraform can inspect and destroy environment state later.
The user also needs permission to create the role assignments.

## 2. Configure and apply the bootstrap

The bootstrap creates:

- A shared state resource group, Storage Account, and private `tfstate`
  container.
- The `dev` and `prod` application resource groups.
- A separate Entra application, service principal, and OIDC credential for each
  GitHub Environment.
- Scoped deployment and state access roles for each identity.

Copy the example and fill in the subscription and repository IDs:

```bash
cp infra/bootstrap/terraform.tfvars.example infra/bootstrap/terraform.tfvars
```

Edit `infra/bootstrap/terraform.tfvars`:

| Variable | Value |
|---|---|
| `project_name` | Base name used for both environments, default `foundry-agent` |
| `subscription_id` | Azure subscription ID selected in step 1 |
| `github_owner` | GitHub owner or organization name |
| `github_repository` | Repository name |
| `github_owner_id` | Numeric GitHub owner ID |
| `github_repository_id` | Numeric repository ID |
| `location` | Azure region, default `canadaeast` |
| `state_storage_account_prefix` | Lowercase prefix for the globally unique state account |

For a fork, look up the numeric GitHub IDs with:

```bash
gh api repos/OWNER/REPOSITORY --jq '{owner_id: .owner.id, repository_id: .id}'
```

<details open>
<summary>Match GitHub IDs to the bootstrap inputs</summary>

Copy `owner_id` into `github_owner_id` and `repository_id` into `github_repository_id`. Use the values from your own repository.

<img src="docs/images/repository-ids.png" width="460" alt="GitHub CLI JSON with owner_id and repository_id highlighted.">

</details>

Initialize, review, and apply the bootstrap:

```bash
terraform -chdir=infra/bootstrap init
terraform -chdir=infra/bootstrap plan
terraform -chdir=infra/bootstrap apply
```

<details open>
<summary>See bootstrap initialization and the resulting Azure resources</summary>

![Terraform initializes providers, then shows the dev and prod resource names and shared state storage after apply.](docs/images/bootstrap-init.gif)

The clip skips from initialization to the final outputs. Review the plan before approving the apply.

</details>

Keep `infra/bootstrap/terraform.tfstate` and its backup private. This local
state manages the shared backend, identities, role assignments, and application
resource groups. Do not delete the state file after an apply.

## 3. Configure GitHub Environments and variables

In the repository on GitHub, open **Settings → Environments → New environment**.
Create an environment named `dev`, then repeat to create `prod`. Environment
names are case-sensitive and must match the workflow names exactly.

If GitHub shows the protection settings for `prod`, configure them as follows:

1. In **Settings → Environments**, select `prod`.
2. Under **Deployment protection rules**, choose **Required reviewers** and
   add the GitHub user or team that must approve production jobs. Enable
   **Prevent self-review** if shown.
3. Under **Deployment branches and tags**, choose **Selected branches and
   tags**.
4. Select **Add deployment branch or tag rule**, enter `main`, and save the
   rule.
5. Save the environment protection rules.

When required reviewers are configured, both **Deploy prod** and production
**Ingest knowledge** pause before using the production OIDC identity. For both
manual workflows, select `main` in the branch dropdown; the ingestion workflow
also asks you to select `prod` as its target environment.

If **Required reviewers** is missing, this repository's visibility and GitHub
plan do not support that rule. GitHub currently limits required reviewers on
Free, Pro, and Team plans to public repositories. To require production
approval in a private repository, use a GitHub plan that supports it. Until then,
the production workflows remain manual and check CI/dev status where applicable,
but GitHub will not pause them for approval. If the deployment branch selector
is also unavailable, the production workflows still reject manual runs started
from any branch other than `main`. [GitHub environment protection rules](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments)

After creating both GitHub Environments, authenticate GitHub CLI:

```bash
gh auth login
gh auth status
```

Set the variables automatically for each environment:

```bash
python scripts/print_github_environment.py --environment dev --set-github
python scripts/print_github_environment.py --environment prod --set-github
```

<details open>
<summary>Watch the helper configure dev and prod</summary>

![The helper confirms each environment and leaves the optional vector store ID unchanged.](docs/images/github-environments.gif)

</details>

The helper reads bootstrap outputs and stores the four `AZURE_*` identifiers
as **Environment secrets** for log masking. Other settings use **Environment
variables**. Create both environments and configure protection rules first.
The shared state names
and `PROJECT_NAME` are the same in both environments. It leaves
`FILE_SEARCH_VECTOR_STORE_ID` unchanged; set that manually only when adopting a
vector store already in the same environment.

<details open>
<summary>Verify the variables in GitHub Settings</summary>

Open **Settings → Environments → dev**. Verify the four `AZURE_*` entries under **Environment secrets** and the remaining settings under **Environment variables**. Repeat for `prod` using its own identity and resource names.

<img src="docs/images/github-variables.png" width="840" alt="GitHub dev environment with four Azure secrets and eight environment variables.">

</details>

To print values for manual entry instead, omit `--set-github`:

```bash
python scripts/print_github_environment.py --environment dev
python scripts/print_github_environment.py --environment prod
```

Do not copy `AZURE_CLIENT_ID` or `AZURE_PRINCIPAL_ID` from `dev` into `prod`.

For manual entry, put the four `AZURE_*` rows in Environment secrets and the remaining rows in Environment variables.

| Variable | Purpose |
|---|---|
| `AZURE_CLIENT_ID` | Environment-specific OIDC application client ID |
| `AZURE_TENANT_ID` | Entra tenant ID |
| `AZURE_SUBSCRIPTION_ID` | Azure subscription ID |
| `AZURE_PRINCIPAL_ID` | Environment-specific service principal object ID |
| `TF_STATE_RESOURCE_GROUP` | Shared resource group containing remote state |
| `TF_STATE_STORAGE_ACCOUNT` | Shared state Storage Account |
| `TF_STATE_CONTAINER` | Shared private state container |
| `PROJECT_NAME` | Shared base name, `foundry-agent` |
| `FOUNDRY_RESOURCE_GROUP` | Environment-specific application resource group |
| `FOUNDRY_ACCOUNT_NAME` | Environment-specific Foundry account name |
| `FOUNDRY_PROJECT_NAME` | Environment-specific Foundry project name |
| `AGENT_MODEL` | Optional model deployment override |
| `FILE_SEARCH_VECTOR_STORE_ID` | Optional ID for adopting a vector store in this same environment |

Leave `FILE_SEARCH_VECTOR_STORE_ID` blank for a new environment. Never use the
dev vector store ID in prod. The Blob manifest becomes authoritative after the
first ingestion.

The `dev` and `prod` environments must each have all required settings, even
when some shared values are identical. These identifiers are not credentials;
Azure authentication uses OIDC and does not require a client secret.

## 4. Run CI and deploy dev

After protecting `main` and both environments, open **Settings → Secrets and
variables → Actions → Variables**. With `--set-github`, the helper creates the repository variable
`ENABLE_AZURE_WORKFLOWS` with value `false` if missing and preserves existing values.
Set it to `true` when ready to enable deployments and scheduled ingestion.
Leave it unset or set it to `false` for a documentation-only copy.


![After CI passes on main, dev deploys automatically. Manually promote the same commit to prod, with approval if configured.](docs/images/deployment-flow.svg)

Push or merge a commit to `main`. The `CI` workflow validates Python, YAML, and
both Terraform roots. After CI succeeds for a push, **Deploy dev** checks out
that exact commit and:

1. Authenticates with the `dev` OIDC identity.
2. Initializes the remote state key `foundry-agent-dev.tfstate`.
3. Plans and applies the `dev` infrastructure.
4. Publishes an agent version and runs online smoke evaluations only if the
   dev File Search vector store has been initialized.

Terraform derives names from `PROJECT_NAME` and the environment. A normal push
updates or creates resources; it does not destroy the environment. On the first
deployment, the Foundry account, project, model deployments, Blob account, and
containers are created. On this first deploy, no agent appears yet because the
vector store does not exist. This is expected: the deploy job logs that agent
publication was skipped. Complete steps 5 and 6 to upload and ingest documents;
the ingestion workflow then creates the vector store and publishes the agent.
Find the agent inside the Foundry project in the Foundry portal; it is not a
separate top-level resource in the Azure resource group list.

<details open>
<summary>Verify the dev deployment before promotion</summary>

Match the commit SHA to the change you tested. Both the deployment and the job that records its status should have a check mark.

<img src="docs/images/deploy-dev.png" width="840" alt="Successful Deploy dev run with both deployment and status recording complete.">

</details>

## 5. Upload source documents

Put the files you want to upload in `knowledge/data/`. Supported extensions
are PDF, Markdown, text, DOCX, and HTML. This local folder is a staging area and
is ignored by Git.

<details open>
<summary>Check the local document folder</summary>

Place the source PDF inside `knowledge/data/`. The manifest example lives one level above it.

<img src="docs/images/document-staging.png" width="340" alt="VS Code Explorer showing a PDF under knowledge/data.">

</details>

Set `.env` to the target environment. For dev, use:

```dotenv
PROJECT_NAME=foundry-agent
ENVIRONMENT=dev
FOUNDRY_RESOURCE_GROUP="rg-foundry-agent-${ENVIRONMENT}"
FOUNDRY_ACCOUNT_NAME=foundry-agent-dev-account
FOUNDRY_PROJECT_NAME=foundry-agent-dev-project
```

`PROJECT_ENDPOINT` is not needed by `scripts/upload_knowledge.py`; it uploads
directly to Blob using Azure CLI authentication. Set `PROJECT_ENDPOINT` in
`.env` when running the agent or ingestion locally. GitHub workflows get the
endpoint from Terraform outputs.

For prod, change `ENVIRONMENT` to `prod` and use the names ending in `-prod`.
If you selected a custom `project_name`, use the resource names printed by the
GitHub environment helper instead of the defaults shown above, and set
`PROJECT_NAME` to that same custom base name so the upload script can find the
Storage Account by its Terraform tags.
Then sign in and upload:

```bash
az login
python scripts/upload_knowledge.py
```

The script finds the knowledge Storage Account in the selected application's
resource group, assigns your user `Storage Blob Data Contributor` on
`knowledge-source` if needed, and uploads the local documents. The state
account starts with `tfstate`; the document accounts start with
`knowledgestoredev` or `knowledgestoreprod`. Do not upload source files to
the state account. The 6-character suffix keeps the account name within Azure's
24-character limit while making it globally unique.

If the script just granted Blob access, leave it running while permissions
take effect. In this example, the upload succeeds after two retries.

![The uploader confirms one document, retries Blob access twice and reports one successful upload.](docs/images/blob-upload.gif)

<details open>
<summary>Read the upload confirmation</summary>

Check the storage account, container and uploaded file count. The final line points to the separate ingestion workflow.

<img src="docs/images/upload-result.png" width="840" alt="Terminal showing the dev resource group, Blob container and one uploaded document.">

</details>

You can also upload with **Azure Portal → Storage Account → Data storage →
Containers → knowledge-source → Upload**. Upload to the account for the target
environment.

## 6. Ingest documents into File Search

In GitHub, open **Actions → Ingest knowledge → Run workflow**, choose `dev` or
`prod`, and start the run. Select `main` in the branch dropdown. The selected
GitHub Environment is used for Azure authentication. A `prod` run pauses for
reviewer approval only if the `prod` Environment has the Required reviewers rule.

The workflow downloads that environment's Blob source and manifest, updates its
own File Search vector store, saves the manifest back to its own
`knowledge-manifest` container, publishes a new researcher agent version when
the source changed, and runs smoke evaluations. Empty source containers fail
safely. Dev also has a daily scheduled source check; prod ingestion is manual.

Blob changes do not trigger GitHub Actions by themselves. Run the workflow
manually after uploading when you want to publish the updated knowledge.

<details open>
<summary>Verify that File Search indexed the upload</summary>

This earlier log illustrates the stages. The public workflow suppresses detailed sync output to keep filenames private. This run uploaded one changed file, saved the manifest and reported that the vector store was ready.

<img src="docs/images/file-sync.png" width="840" alt="Ingestion log showing a source download, one changed file and a ready vector store.">

</details>

<details open>
<summary>Check the published agent in the Foundry Playground</summary>

Open the agent in the target project and send a greeting to check that it responds.

![Foundry Playground receives a greeting and returns a reply.](docs/images/playground-chat.gif)

To test retrieval, check that **File search** appears under **Tools**, then
ask a question that only your uploaded document can answer. Verify the cited file.

<img src="docs/images/foundry-playground.png" width="440" alt="Foundry Playground showing the agent model, grounding instructions and File search tool">

</details>

<details open>
<summary>Identify the active agent version</summary>

Open the version menu in the Playground. The **Active** label identifies the published version. Compare its timestamp with your ingestion run.

<img src="docs/images/agent-versions.png" width="620" alt="Foundry version menu showing version 6 as active and earlier versions below.">

</details>

## 7. Promote a tested commit to prod

The `text-embedding-3-small` deployments request 20,000 tokens per minute in
dev and 80,000 in prod. When both use the same quota pool, budget 100,000
tokens per minute in total. If you reduce dev capacity to make room for prod,
wait for Azure to report enough available quota before promoting the commit.

After CI and **Deploy dev** both succeed for a commit on `main`, open
**Actions → Deploy prod → Run workflow** and select `main`. The workflow checks
that CI and the dev deployment succeeded for the selected commit. If configured
and supported by the repository's GitHub plan, the `prod` Environment then
requires reviewer approval before the job authenticates to Azure.

The production job checks out the same commit, uses the prod OIDC identity and
the `foundry-agent-prod.tfstate` state key, applies only prod resources, and
publishes/evaluates the prod agent if prod knowledge has been ingested. Dev and
prod have separate Foundry projects, Blob accounts, manifests, and vector
stores. Documents must be uploaded and ingested into prod explicitly.

Both deployment and ingestion use a shared per-environment concurrency group.
This prevents a code deployment and knowledge ingestion from publishing agent
versions to the same environment at the same time.

## Local agent and evaluations

After a successful **Actions → Ingest knowledge** run, open that run and select
**Summary**. It displays the `FILE_SEARCH_VECTOR_STORE_ID` for the selected
environment. Copy that value into `.env` and set `PROJECT_ENDPOINT` to the
endpoint for the same environment. This avoids downloading the Blob manifest or
assigning yourself a Blob reader role. The ID is not a secret.

If the GitHub workflow run predates this summary feature, push the workflow
update to `main` and run **Ingest knowledge** again. The ID is also persisted in
that environment's private `knowledge-manifest/vector-store.json` Blob.

Run the local agent and evaluations with the matching endpoint and vector-store
ID:

```bash
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m src.app.main
python -m evals.run_evals
```

The local agent uses `FILE_SEARCH_VECTOR_STORE_ID` in `.env` when set; otherwise,
it reads the ID from `knowledge/vector-store.json`. Keep the local manifest and
endpoint associated with the same environment.

<details open>
<summary>Check citations in a local chat</summary>

Ask about a fact in a staged document. Check the filename under **Sources**, then open that file and verify the answer against the original text.

<img src="docs/images/local-retrieval.png" width="840" alt="Local question and answer followed by a PDF under Sources.">

</details>

## Destroy an environment or the entire setup

Use Terraform rather than deleting managed application resources in the Azure
Portal. Destroying an application environment deletes its Foundry project,
model deployments, knowledge Storage Account, source documents, manifest, and
File Search vector store. Back up any source documents you want to keep before
proceeding.

### Destroy only dev or prod

Copy the matching example file and fill in the Azure subscription and that
environment's GitHub principal ID from the `AZURE_PRINCIPAL_ID` line printed
by the helper. For dev, run `python scripts/print_github_environment.py
--environment dev`; for prod, use `--environment prod`.

```bash
cp infra/environments/dev.tfvars.example infra/environments/dev.tfvars
# For production, copy prod.tfvars.example to prod.tfvars instead.
```

Edit the copied file and replace `REPLACE_WITH_AZURE_SUBSCRIPTION_ID` and
`REPLACE_WITH_DEV_GITHUB_PRINCIPAL_OBJECT_ID` (or the prod equivalent) with
the values printed for that environment. Keep `environment` and
`github_principal_id` matched to the environment being destroyed.

If an older ignored `dev.tfvars` or `prod.tfvars` already exists, replace its
contents with the new example fields. The old per-resource name variables are
no longer used; names now come from `project_name` and `environment`.

Sign in locally; bootstrap gives this user state-container data access:

```bash
az login
az account set --subscription "<subscription-name-or-id>"

export TF_STATE_RESOURCE_GROUP="$(terraform -chdir=infra/bootstrap output -raw tf_state_resource_group)"
export TF_STATE_STORAGE_ACCOUNT="$(terraform -chdir=infra/bootstrap output -raw tf_state_storage_account)"
export TF_STATE_CONTAINER="$(terraform -chdir=infra/bootstrap output -raw tf_state_container)"
```

Initialize the selected environment state. Use `dev.tfvars` and the `dev`
state key for dev; use `prod.tfvars` and the `prod` key for production:

```bash
terraform -chdir=infra/terraform init -reconfigure \
  -backend-config="resource_group_name=${TF_STATE_RESOURCE_GROUP}" \
  -backend-config="storage_account_name=${TF_STATE_STORAGE_ACCOUNT}" \
  -backend-config="container_name=${TF_STATE_CONTAINER}" \
  -backend-config="key=foundry-agent-dev.tfstate" \
  -backend-config="use_azuread_auth=true"

terraform -chdir=infra/terraform destroy \
  -var-file=../environments/dev.tfvars
```

For prod, change the state key to `foundry-agent-prod.tfstate` and use
`prod.tfvars`. Review the Terraform destruction plan before confirming. The
application resource group remains because bootstrap owns it; destroying the
bootstrap later removes both application resource groups.

### Destroy the entire setup

First destroy **both** application environments as described above, one at a
time. Then remove the shared backend, identities, and resource groups using
the local bootstrap state:

```bash
terraform -chdir=infra/bootstrap plan -destroy -var-file=terraform.tfvars
terraform -chdir=infra/bootstrap destroy -var-file=terraform.tfvars
```

This removes the shared state Storage Account and both GitHub OIDC identities,
so GitHub deploy and ingestion workflows will stop working until bootstrap is
applied again and the `dev`/`prod` GitHub Environment variables are repopulated.
Keep the local bootstrap state file; after destroy it records an empty
bootstrap and can manage the next fresh apply. Do not delete resource groups or
the state Storage Account manually while Terraform still needs their state.

## FAQ

**Why is the agent missing after the first deployment?**

Terraform creates the project and models. The first successful [ingestion](#6-ingest-documents-into-file-search)
creates the store and publishes the agent when the manifest changes.

**Does uploading a new file immediately change answers?**

No. Run ingestion after the upload or wait for the daily dev check. Prod
requires a manual run. See the [document lifecycle](docs/architecture.md#document-lifecycle).

**Does promotion copy the dev data?**

No. Promotion selects code. Each environment has its own source documents,
manifest and vector store. See [environment boundaries](docs/architecture.md#environment-boundaries).

**Can I use a different model?**

Set `AGENT_MODEL` to a compatible deployment in the target project. The
override selects a deployment. [Terraform](infra/terraform/models.tf) still
provisions the models declared in code.

## Repository layout

![Project folders and their responsibilities](docs/images/project-structure.svg)

<details>
<summary>View paths and individual workflow files</summary>

```text
agents/researcher/                Declarative agent definition and instructions
src/app/                          Runtime, CLI, chat, configuration, and tools
src/knowledge/                    File Search vector-store ingestion
evals/                            Online smoke evaluations
infra/
  bootstrap/                       Shared backend, app resource groups, OIDC
  terraform/                       One environment-aware Foundry Terraform root
  environments/                    Local dev/prod variable examples
scripts/                           GitHub variable printer and Blob uploader
.github/workflows/
  ci.yml                            Validation before deployment
  deploy.yml                        Auto deploy to dev after successful CI
  deploy-prod.yml                   Manual production promotion
  deploy-environment.yml            Shared deployment implementation
  ingest-knowledge.yml              Manual dev/prod ingestion; daily dev check
```

</details>

## Contributing and license

See [Contributing](CONTRIBUTING.md) for local checks and [Security](SECURITY.md)
for private reports. This project is available under the [MIT License](LICENSE).
