# Security and access

[Walkthrough](../README.md) · [Environment boundaries](architecture.md#environment-boundaries)

## GitHub identities

[Bootstrap](../infra/bootstrap/main.tf) creates a separate Entra application
and service principal for each environment. The federated subject includes
the repository owner, repository name, numeric IDs and GitHub Environment.
[GitHub OIDC](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-azure)
lets the workflow authenticate without storing an Azure client secret.

Each deployment principal has broad rights in its application resource group,
including Contributor and User Access Administrator. Review changes to workflows
and infrastructure before merging. Restrict prod deployments to `main` and
configure [required reviewers](../README.md#3-configure-github-environments-and-variables)
where available. Manual dispatch alone does not require a second reviewer.

## Terraform state

**Both workflow identities can read and write the shared state container.**
The `github_state_access` role assignment grants Storage Blob Data Contributor
at container scope. Distinct state keys keep normal operations separate, but
a principal with this role can access both files. For strict isolation, use
separate containers with separately scoped roles and plan a state migration
before changing backend settings.

Protect local bootstrap state and its backup. Limit access to plans, state
exports and logs. Review staged files with `git diff --cached --name-only`
before committing.

## Document access

The [knowledge storage configuration](../infra/terraform/knowledge.tf) grants
the workflow read access to the source container and contributor access to
the manifest container. The uploader uses an Azure CLI user with write access.

- Only upload documents approved for the target audience. Test with synthetic data first.
- Check citations against source files before relying on answers.
- Keep real `.env` files, documents, manifests and evaluation reports private.
  Redact identifiers, credentials and personal data from screenshots and recordings.
