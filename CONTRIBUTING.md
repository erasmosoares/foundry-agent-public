# Contributing

Start from a branch based on `main`. Describe the change, its motivation and
the checks you ran in your pull request. Use synthetic documents in examples
and tests. See [the security policy](SECURITY.md) for private reports.

## Local checks

From the repository root, with Python 3.11+ and Terraform 1.9+ installed,
use a fresh checkout or a working tree without an active Terraform backend.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
terraform fmt -check -recursive infra
for dir in infra/bootstrap infra/terraform; do
  terraform -chdir="$dir" init -backend=false -lockfile=readonly
  terraform -chdir="$dir" validate
done
```

These checks do not deploy resources. Online evaluations use Azure and may
incur charges. Keep generated reports, local configuration and state out of Git.
Review the staged diff and update the walkthrough if the setup changes.
