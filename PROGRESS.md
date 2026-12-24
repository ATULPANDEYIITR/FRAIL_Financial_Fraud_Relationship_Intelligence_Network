# FRAIL engineering progress

Last updated: 2026-12-24

## Current state

The implementation is published to the public `main` branch. The original repository state is preserved by `backup-before-agent` at commit `e66447e865915e0728656e22dea228902f0a1029`.

## Completed

- Aligned app/API/package/container metadata at version 1.1.0.
- Added clickable linked-evidence references from pass-through signals to the earlier matching transaction; linked references load on demand even outside the initial dashboard page.
- Tightened pass-through matching to same-currency amounts within a 0.8×–1.25× band.

- Added robust same-currency sender baseline amount outliers using median absolute deviation, with five-observation warm-up.
- Added temporal fan-in/fan-out bursts, rapid pass-through matching with linked transaction IDs, and new risk explanations.
- Added weighted directed PageRank, UTC trend buckets, risk-driver counts and contributions, sender-count and per-currency volume HHI, and account dossiers.
- Added a dedicated Advanced Intelligence dashboard with trend visualization, centrality rankings, behavioural motifs, concentration summaries, and drill-down account dossiers.
- Added atomic UTF-8 CSV ingestion with strict headers, 2 MB / 500-row limits, row-level errors, and audit actor attribution.
- Added spreadsheet-formula protection for CSV exports.
- Expanded tests for advanced analytics, PageRank, amount outliers, temporal motifs, account dossiers, CSV import and CSV formula protection.
- Updated test client to httpx2, Python test dependencies to current CI-tested minimums, GitHub Actions to Node 24-compatible action versions, and CI with JavaScript syntax plus Docker image build.

- Started the advanced intelligence milestone: added the design and implementation for temporal fan-in/fan-out detection, rapid pass-through links, robust median/MAD amount deviation, weighted directed PageRank, risk-driver decomposition, currency-aware concentration analysis, daily activity trends, and account-level dossiers. Regression coverage is being expanded with the new endpoints.

- Verified the connected GitHub account has admin, maintain, pull, and push permissions. The default branch is unprotected.
- Inspected the baseline README, source, tests, configuration, commit history, issue/PR collections, branches, and Actions status.
- Created `backup-before-agent` at the exact pre-change commit.
- Replaced the print-only starter with a FastAPI application, SQLite persistence, a responsive analyst dashboard, and synthetic demonstration data.
- Added deterministic explainable risk signals: high value, transfer velocity, new relationship, round amount, potential circular flow, and recipient connectivity.
- Added account graph aggregation, connected-component metrics, per-currency monetary rollups, transaction search, filters, CSV export, and bulk JSON ingestion.
- Added case creation, status transitions, editable case notes, and application-level audit events.
- Added Pydantic input validation, API-key checks for analytical and mutation endpoints, production fail-closed settings, security headers, strict content security policy, and CORS allowlists.
- Added Python 3.11–3.13 GitHub Actions test matrix, Ruff lint job, weekly Dependabot updates, Dockerfile, and hardened Compose configuration.
- Added README, changelog, security policy, architecture and threat-model documents, implementation plan, and progress record.
- Latest local regression result: **12 passed**.
- Python bytecode compilation completed successfully with `compileall`.
- Dashboard JavaScript syntax validation completed successfully with `node --check`.
- Local Uvicorn smoke test returned HTTP 200 for both the dashboard and health endpoint.
- GitHub Actions run `51500482290` on commit `c92105ed416baf5ffc1f8fdfb5ecaad575947917` passed: Ruff and tests on Python 3.11, 3.12, and 3.13.

## Key published commits

- `724e1fb` — add plan and progress tracking.
- `ca50924` — implement risk engine, persistence, and case APIs.
- `06398b5` — build the responsive analyst workspace.
- `e9b14d7` — add CI and container deployment configuration.
- `c92105e` — correct the CI workflow setup.
- `ee8e155` — expose signal explanations and case-note editing.
- `02f3f38` — tighten content security policy and add regression checks.
- `d184e5a` — forward risk-threshold settings into Compose.

## Baseline findings

- Initial repository had two commits, no issues, no pull requests, and no workflow runs.
- `main.py` only printed an initialization message.
- `requirements.txt` was empty.
- The original test asserted `True` and did not exercise application behavior.
- Repository history began at commit `e66447e865915e0728656e22dea228902f0a1029`.

## Decisions

- Use FastAPI + SQLite + vanilla JavaScript to keep the project deployable without a separate frontend build system or an external database.
- Use synthetic sample transfers only; no real customer or account information is bundled.
- Keep risk rules deterministic and interpretable. Scores are review-prioritisation signals, not findings of fraud.
- Preserve money by currency; do not sum unlike currencies without an explicit foreign-exchange policy.
- Protect all analytical and mutation routes whenever `API_KEY` is configured; leave health and non-secret settings public for health checks and bootstrap.
- Preserve the original state on a backup branch because the available GitHub connector does not expose a tag-creation operation. No tag has been claimed as created.
- Do not provision a hosting provider or paid resource.

## Pending / environmental limitations

- The CI run for the newest advanced commit is pending; previous complete matrix and Ruff run passed on `c92105e`. The current workflow also runs tests, JavaScript syntax validation, Ruff, and a Docker image build. Check the newest run before calling the release complete.
- A fresh clone from GitHub could not be performed from the sandbox because outbound DNS resolution for `github.com` failed. The GitHub Actions runner performs checkout, dependency installation, lint, and tests.
- Docker is not installed in the sandbox; the image and Compose stack have not been built or executed here.
- Ruff is not installed locally; its CI job passed on the earlier tested revision.
- `pip check` reports an unrelated pre-existing shared-environment conflict: installed `moviepy 2.2.1` requires `pillow<12`, while the environment has Pillow 12.3.0. FRAIL does not depend on either package.
- No production hosting target or deployment credentials were provided. No live URL exists.
- The connected GitHub actions do not expose tag creation. `backup-before-agent` is the recovery branch, not a release tag.
- Before real financial data is used, the residual risks in `SECURITY.md` and `docs/THREAT_MODEL.md` must be addressed, including identity and role-based authorisation, rate limiting, tamper-evident audit storage, formal model validation, privacy controls, and infrastructure review.
