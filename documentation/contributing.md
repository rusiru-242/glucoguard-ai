# Contributing

GlucoGuard AI is a research prototype, not a clinical diagnosis tool.

## Workflow

- One branch per change; Conventional Commits (`type(scope): summary`, see CLAUDE.md).
- Before pushing, run the CI jobs locally in a fresh LF clone of the commit:

  ```
  powershell -File scripts/ci_local.ps1     # Windows
  scripts/ci_local.sh                       # Linux / macOS
  ```

  A run in the working tree can pass on files CI never sees (uncommitted, git-ignored or CRLF).
- Open a pull request into `main` and merge only when every CI check is green.

## Branch protection for `main` (recommended)

Runs #11 to #16 failed at the Backend job's Mypy step, and two pull requests were merged into
`main` while red. A failing step also skips the steps after it (here the report-number check and
pytest), so a red check can hide further failures. GitHub can refuse such merges.

In GitHub: **Settings → Branches → Add branch protection rule** (or **Rules → Rulesets**) for
`main`:

1. **Require a pull request before merging.**
2. **Require status checks to pass before merging**, with **Require branches to be up to date
   before merging**. Add these checks (the job names in `.github/workflows/ci.yml`; they appear
   in the search box after one run on a pull request):
   - `Backend (lint, types, tests, coverage)`
   - `Frontend (lint, format, types, tests, build)`
   - `Contract (generated API types and frontend metadata)`
   - `Security (gitleaks, pip-audit, npm audit)`
   - `Container (docker build, compose up, smoke test)`
3. **Do not allow bypassing the above settings** (applies the rule to administrators too).
4. Optional: **Block force pushes** and **Restrict deletions**.

If a job is renamed in `ci.yml`, update the required checks as well: GitHub waits forever for
a required check that no longer runs.
