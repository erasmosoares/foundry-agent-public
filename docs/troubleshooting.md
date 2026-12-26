# Troubleshooting

[Walkthrough](../README.md) · [Configuration](configuration.md) · [Quota planning](costs-and-quotas.md)

In GitHub Actions, open the first failed step. Record the environment, commit
SHA and error code. The final Terraform exit code alone does not identify the cause.

## InsufficientQuota

Compare the requested units in the error with [models.tf](../infra/terraform/models.tf)
**at the deployed SHA**. A request for 120 embedding units indicates an older
configuration if the current file requests 20 for dev and 80 for prod.

1. Check the model, region, SKU and available units in Azure. Use the
   [worked example](costs-and-quotas.md#shared-quota-example) to account for existing deployments.
2. If the fix changes Terraform, push or merge it to `main`. Re-running the
   earlier failure will still use its earlier commit.
3. Check the dev plan for the new capacity. Wait for apply to finish and
   confirm Azure shows enough free units before promoting the same commit.
4. If there is still a shortfall, adjust the allocation or request more quota.
   A quota error alone does not require a teardown.

## Authentication and Terraform

| Symptom | What to check |
|---|---|
| Azure login rejects the federated identity | Compare the reported subject with [the bootstrap credential](../infra/bootstrap/main.tf). Verify the owner, repository, both numeric IDs and environment name. Check the client ID belongs to that environment. |
| Backend initialization returns 403 | Verify the subscription, tenant, shared backend variables and the workflow principal’s role on the state container. A local CLI login uses a different identity. |
| Plan proposes unexpected new resources | Stop before applying. Check the subscription, project name and backend key against the [state layout](architecture.md#state-and-knowledge-storage). |
| State lock is held | Check for a deployment, ingestion or local Terraform operation on the same key. Let it finish before retrying. |
| Production promotion is blocked | Confirm CI and Deploy dev both succeeded on the selected SHA. Check whether the prod Environment is waiting for a reviewer. |

## Upload, ingestion and chat

| Symptom | Next step |
|---|---|
| Upload retries after a Blob role grant | The uploader retries authorization failures every 30 seconds for up to 20 attempts. If exhausted, check the signed-in user and its role on the source container. |
| First deploy skips the agent | Upload a supported file and run [Ingest knowledge](../README.md#6-ingest-documents-into-file-search) for that environment. |
| No supported documents found | Check the target account’s `knowledge-source` container. An empty source stops the workflow to protect existing indexed files. |
| No new version after ingestion | Check whether the manifest changed. Unchanged content skips publication. Confirm the revised file reached Blob Storage. |
| Store ID mismatch | Compare the run summary, local settings and manifest. Use a matching endpoint and store from the same project. |
| Chat answers without the expected source | Check the active agent version, attached store and [File Search trace](architecture.md#components-and-behavior). Test a question with a unique answer in the document. |
