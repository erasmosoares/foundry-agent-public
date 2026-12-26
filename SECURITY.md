# Security policy

## Report a vulnerability

Use **Security → Report a vulnerability** on GitHub when available.
If unavailable, ask the maintainer to enable private reporting without
posting details in an issue. Include the affected commit, impact and a
minimal reproduction using synthetic data. Never include tokens, state
files, real customer documents or unredacted logs.

## Publication and access checklist

- Start with a new repository and a new bootstrap. Never reuse a different
  repository’s deployment identity, environment credentials or Terraform state.
- Enable private vulnerability reporting, secret scanning and push protection
  where available. Review fork workflow runs before approving them.
- Protect `main` with pull requests, review and the CI validation check.
  Restrict both GitHub Environments to `main`. Require independent approval
  for production where supported. If unavailable, leave prod unconfigured.
- Review [state access](docs/security.md#terraform-state). Both deployment
  identities have contributor access to the same container. Use separate
  backends before handling workloads that require strict isolation.
- Store Azure IDs as Environment secrets. Review workflow changes before
  merging. Secret masking cannot protect every transformed value or error.
  Public logs and summaries can include resource names and vector store IDs.
  Use synthetic documents and filenames for public demonstrations.
- Only enable the repository variable `ENABLE_AZURE_WORKFLOWS=true` after
  these checks. Leave it unset for local development or CI alone.

If sensitive content appears in a public run, restrict access, revoke exposed
credentials, review activity and remove affected logs. Deleting logs alone
does not invalidate credentials.
