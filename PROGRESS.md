# FRAIL engineering progress

Last updated: 2026-12-24

## Current state

Implementation is prepared locally and ready for publication to main. The original branch was preserved as backup-before-agent at commit e66447e865915e0728656e22dea228902f0a1029.

## Completed

- Confirmed GitHub repository ownership and admin, maintain, pull, and push permissions.
- Confirmed main is unprotected and the repository is public.
- Inspected the complete tracked project surface, commit history, branches, issues, pull requests, and workflow runs.
- Created the backup-before-agent branch at the unchanged starting commit.
- Replaced the print-only scaffold with a FastAPI application and a responsive browser interface.
- Added SQLite persistence for transactions, investigation cases, and audit events.
- Added deterministic explainable risk rules, account graph aggregation, connected-component metrics, transaction filtering, and CSV export.
- Added API-key checks for analytical and mutation routes when a key is configured. Production startup fails closed without a strong API_KEY.
- Added request validation, a declared request-body size limit, security headers, strict same-origin defaults, and currency-aware rollups.
- Added Dockerfile, Docker Compose, CI workflow, environment example, architecture notes, threat model, changelog, and security reporting guidance.
- Local test result: 12 passed.
- Python bytecode compilation completed successfully with compileall.
- JavaScript syntax validation completed with node --check.
- Uvicorn smoke test served the dashboard (200) and health endpoint (200) on localhost.

## Baseline findings

- Initial repository had two commits, no issues, no pull requests, and no workflow runs.
- main.py only printed an initialization message.
- requirements.txt had no runtime dependencies.
- The only original test asserted True and did not exercise application behavior.
- A fresh baseline clone/test could not be run because outbound DNS resolution for github.com was unavailable. Source inspection was performed through the connected GitHub integration.

## Decisions

- Use FastAPI + SQLite + vanilla JavaScript to keep the application deployable without a frontend build pipeline or an external database service.
- Use only synthetic demo transactions; do not introduce real customer data or third-party data dependencies.
- Keep risk rules deterministic and explainable. Scores are triage indicators, not findings of fraud.
- Preserve money by currency. Never add amounts denominated in different currencies without an explicit FX conversion policy.
- Protect all analytical and mutation endpoints when API_KEY is configured; leave health and non-secret settings endpoints public.
- Use the backup branch as the pre-change recovery point because the available GitHub connector does not expose tag creation. No tag has been claimed as created.
- Do not provision a hosting provider or paid resource. The repository includes container deployment configuration only.

## Verification still required

- Publish the reviewed implementation to main and verify the resulting GitHub commit/ref.
- Check GitHub Actions after publication; the workflow cannot be reported as passing until a run completes.
- Run a fresh clone/install/test on a network-enabled runner and exercise the Docker image/Compose configuration.
- No production URL exists because no hosting target or deployment credentials were supplied.
- Ruff and Docker are not installed in the isolated execution environment; CI is configured to install Ruff. The Docker image and Compose stack remain unbuilt here.
- pip check reports an environment-level conflict unrelated to FRAIL: installed moviepy 2.2.1 requires pillow<12 while the shared runtime has Pillow 12.3.0. FRAIL does not depend on either package.
- The connected GitHub action set does not include creating lightweight or annotated tags.
