# Architecture

## Overview

Azure Blob Storage is the canonical source for documents. A separate GitHub
Actions workflow downloads that source, synchronizes it with Foundry File
Search, persists the vector-store manifest, and publishes the updated agent.

![Document ingestion, deployment, chat retrieval and Azure access for the Foundry agent](images/architecture.svg)

Blob changes do not directly trigger GitHub Actions. A daily scheduled workflow
polls for the current source; run it manually after an upload to publish the
change immediately.

## Document lifecycle

![An uploader stages files in Blob Storage. Ingestion synchronizes File Search and updates the manifest before publishing changes. Chat retrieves indexed text.](images/document-lifecycle.svg)

The source container determines what belongs in the index. Removing a local file
alone leaves the Blob in place. Check the source before the next synchronization.

## Project structure

![Project folders grouped by agent runtime, knowledge ingestion, deployment, testing and documentation](images/project-structure.svg)

## Components and behavior

| Component | Purpose |
|---|---|
| `knowledge-source` Blob container | Private, canonical document source, created by Terraform. |
| `knowledge-manifest` Blob container | Stores `vector-store.json` across workflow runs. |
| `python -m src.knowledge.ingestion` | Synchronizes files staged under `knowledge/data/` with File Search, using SHA-256 hashes and file IDs from the manifest. |
| Foundry File Search | Parses, chunks, embeds, and retrieves documents attached to the vector store. |
| Python agent host | Creates or reuses a versioned prompt agent and sends chat turns through the Foundry Responses API. |
| `.github/workflows/deploy.yml` and `deploy-environment.yml` | After CI succeeds on `main`, applies dev Terraform, reads its vector manifest, publishes the agent, and runs smoke evaluations when a store exists. |
| `.github/workflows/deploy-prod.yml` | Manually promotes the same commit after successful CI and dev deployment; the GitHub `prod` Environment can require reviewer approval. |
| `.github/workflows/ingest-knowledge.yml` | Manually ingests dev or prod source documents into that environment's File Search vector store; dev is also checked daily. |

The ingestion workflow fails safely if the source container is empty so an
accidental empty upload does not detach every existing vector-store file. New
and changed content is uploaded once; replaced and removed known files are
removed from the vector store. A first-time adoption of an existing vector
store uses unique filenames to avoid duplicating its current files.

<details open>
<summary>Recognize a File Search call in Foundry</summary>

Expand a response in the conversation view. A `file_search` entry before the message shows that the agent called the retrieval tool. Check the cited document to verify the answer.

<img src="images/file-search-trace.png" width="840" alt="Conversation tree showing a file_search tool call followed by a message.">

</details>

## Terraform infrastructure

Terraform uses two root configurations. Run the bootstrap locally first so
GitHub Actions has an Azure identity and a place to store state before it
deploys either environment.

![Local bootstrap creates shared resources. CI deploys dev, then a manual promotion deploys the tested commit to prod.](images/terraform-lifecycle.svg)

### Shared setup

[infra/bootstrap](../infra/bootstrap) creates the shared Terraform state
resource group, storage account and Blob container. It also creates a resource
group and a separate Microsoft Entra application and service principal for each
environment. Each federated credential lets the corresponding GitHub Environment
authenticate to Azure through OpenID Connect (OIDC).

Use the [bootstrap outputs](../infra/bootstrap/outputs.tf) to configure the
GitHub Environment variables for Azure authentication and remote state.
Keep `infra/bootstrap/terraform.tfstate` private and backed up locally.
Terraform needs it to update or remove the shared resources later.

<details open>
<summary>Compare the dev and prod bootstrap outputs</summary>

Each environment has its own client ID, principal ID and resource group. The `tf_state_*` values below both blocks identify the shared backend.

<img src="images/bootstrap-outputs.png" width="840" alt="Terraform output groups the two environment identities above the shared state settings.">

</details>

### Environment deployment

The [deployment workflow](../.github/workflows/deploy-environment.yml) runs
[infra/terraform](../infra/terraform) once per target environment. It passes
settings through `TF_VAR_*` variables, initializes the Azure Blob backend,
creates a plan and applies that saved plan. For local runs,
[infra/environments](../infra/environments) contains example variable files.

| Terraform file | What it manages |
|---|---|
| [main.tf](../infra/terraform/main.tf) | Looks up the resource group created during bootstrap. |
| [foundry.tf](../infra/terraform/foundry.tf) | Creates the Foundry account and researcher project. |
| [models.tf](../infra/terraform/models.tf) | Deploys the chat and embedding models. |
| [knowledge.tf](../infra/terraform/knowledge.tf) | Creates private document and manifest containers in a separate storage account. Grants the workflow read access to documents and contributor access to the manifest. |
| [outputs.tf](../infra/terraform/outputs.tf) | Exposes the project endpoint, model deployment name and storage locations to GitHub Actions. |

<details open>
<summary>Find the deployed models and agent in Foundry</summary>

The **Type** column distinguishes the two model deployments from the agent. This example shows the project after the agent was published.

<img src="images/foundry-resources.png" width="840" alt="Recent work lists the agent, text-embedding-3-small and gpt-4.1-mini.">

</details>

## Environment boundaries

![Dev and prod have separate applications, knowledge stores and state keys. Both identities can access the shared Terraform state container.](images/environment-boundaries.svg)

### State and knowledge storage

Terraform records the Azure resources it manages in a separate state blob for
each environment. With the default project name, the shared container holds
`foundry-agent-dev.tfstate` and `foundry-agent-prod.tfstate`. Each workflow
identity selects its own key. Both identities have contributor access to the
[shared state container](security.md#terraform-state).

Each environment also has its own knowledge storage account. The ingestion
workflow uses `knowledge-manifest/vector-store.json` to track which documents
are indexed. Terraform creates the containers, while ingestion updates the
vector store and publishes the agent when documents change.

## Deployment sequence

Pull requests and pushes to `main` run Python tests and Terraform validation.
After CI succeeds on `main`, GitHub Actions deploys that commit to `dev`.
A manual promotion deploys the same commit to `prod` after the dev deployment
succeeds. Each deployment uses the target environment’s identity and state.

In the **Deploy dev** job, follow the Terraform steps to see when the workflow
connects to remote state, saves a plan and begins applying it.

![GitHub Actions initializes the Azure backend, locks state for planning and starts applying the saved plan.](images/dev-terraform.gif)
