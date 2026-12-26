# FRAIL engineering progress

Last updated: 2026-12-26

## Current state

The 1.3.0 implementation is published to the public `main` branch. The proposed 1.7.0 named-user and PostgreSQL investigation release is on `feature/named-auth-postgres-cases-v1.7`; its application/package/container version is **1.7.0**. The original repository state is preserved by `backup-before-agent` at commit `e66447e865915e0728656e22dea228902f0a1029`.

## Completed

- Replaced the print-only scaffold with a FastAPI application, SQLite persistence, synthetic demonstration transactions, and a responsive analyst dashboard.
- Added transaction validation, atomic JSON bulk insert, atomic bounded CSV ingestion, spreadsheet-safe CSV export, and per-currency rollups.
- Added deterministic and explainable rules for high-value transfers, sender velocity, new account relationships, round values, circular flows, recipient connectivity, fan-in/fan-out bursts, rapid pass-through matching, and robust sender-baseline amount outliers.
- Added account relationship networks, connected components, weighted directed PageRank, UTC activity trends, rule-driver breakdowns, sender-count/volume concentration, account dossiers, and directed shortest-path exploration up to six hops.
- Added an ASGI-level 2 MB request-body cap that counts actual streamed bytes as well as checking Content-Length, rejecting chunked oversized payloads and malformed/conflicting request framing.
- Added an Advanced Intelligence workspace, risk-signal drill-down, linked pass-through evidence navigation, case creation, editable investigation notes, and audit UI.
- Added SHA-256 hash-linked audit events, migration of earlier unchained audit rows, and `/api/audit/verify`.
- Added case evidence JSON packs with direct transaction records, linked pass-through records, bounded account context, graph evidence, relevant audit events, and a reproducible SHA-256 digest.
- Added UI controls to download case evidence packs and verify the retained audit chain.
- Added a dependency-free offline evidence-pack verifier with strict JSON-array and integer-count validation, plus dialog-state guards for linked-record navigation.
- Expanded audit tests to verify a two-event hash link and detect modification of the earlier event.
- Added production API-key checks, fail-closed production settings, CORS restrictions, content security policy and other security headers, request validation and size limits.
- Added Dockerfile and hardened Compose configuration; CI includes a three-version Python test matrix, Ruff, JavaScript syntax validation, and Docker image build.
- Added Dependabot, README, changelog, security policy, architecture documentation, threat model, plan, and this progress record.
- Aligned API/package/Compose/UI release version to 1.3.0.
- Original state is preserved on `backup-before-agent`.

## Verification

- Final implementation CI run: [51505075071](https://github.com/ATULPANDEYIITR/FRAIL_Financial_Fraud_Relationship_Intelligence_Network/actions/runs/51505075071), on commit `d3d97ff798a8ee0436ee9b8e18ac4fdcd6dc2805`, completed successfully.
- All **43 tests passed** independently on Python 3.11, 3.12, and 3.13.
- Ruff lint passed.
- Dashboard JavaScript syntax check (`node --check src/frail/static/app.js`) passed.
- Docker image build passed.
- Production-mode container smoke test passed: health endpoint and dashboard returned successfully; analytics without a key returned HTTP 401; authenticated analytics returned the expected 16 synthetic demo transactions.
- GitHub Actions performed a fresh repository checkout and dependency installation. The isolated model sandbox could not run a direct local `git clone` because outbound DNS to `github.com` was unavailable; Docker and Ruff executables were not installed locally.
- No production hosting provider was provisioned. The tested container is a CI smoke instance, not a public deployment.

## Key commit groups

- `724e1fb` plan and progress.
- `ca50924` backend, persistence, risk engine, and case APIs.
- `06398b5` responsive analyst dashboard.
- `e9b14d7` CI and container setup.
- `c92105e` corrected CI setup; complete earlier matrix pass.
- `bb84cdd` advanced analytics dashboard.
- `45f9b9a` CSV import, export safety, and intelligence tests.
- `e0a85f4` updated dependencies and CI runtime.
- `3ab2340` linked evidence navigation and version 1.1.0.
- `e13c2df` SHA-256 audit chain.
- `3634886` case evidence packs and audit verification UI.
- `4a69c75` directed shortest-path explorer.
- `e343034` adjacent-node path pairing correction.
- `1d0504d` 1.3.0 version assertion alignment.
- `6792ead` path-edge regression coverage and production-container CI smoke test.

## Decisions and limits

- Use FastAPI + SQLite + vanilla JavaScript to keep the project deployable without a frontend build system or external database.
- Use synthetic sample transfers only; no real customer or account information is bundled.
- Risk scores are analyst-prioritisation heuristics, not findings of fraud or validated predictive probabilities.
- Never aggregate unlike currencies without explicit FX conversion policy.
- API key is a shared access gate, not user-level identity or role-based access control.
- SHA-256 audit chain detects changes in the retained sequence but is not immutable or externally anchored; a database operator can rewrite or truncate the chain.
- Evidence digest is an unsigned consistency check, not a signature or legal proof of provenance. The digest must be preserved independently.
- The original state is preserved on a backup branch because the connected GitHub toolset does not expose tag creation. No tag is claimed as created.
- No hosting target or deployment credentials were supplied. No live production URL exists; no paid hosting resource has been provisioned.

## Remaining work

- The 1.3.0 CI matrix, lint, JavaScript syntax, Docker build, and container runtime smoke test are green on commit `6792ead`.
- Set up independent audit-hash anchoring before treating the audit trail as evidentiary.
- Add enterprise identity, role-based authorisation, rate limiting, immutable external audit storage, formal privacy/retention controls, and independent security/model-governance review before any real financial data is handled.
- Provision a real deployment only when an authorised hosting target and secrets are available.
- Create a release tag when a tag-creation action is available.

## Additional development — v1.3.0

- Added deterministic breadth-first search for shortest observed directed account paths.
- Added a dashboard path-trace form with edge-by-edge linked transaction detail, per-currency volumes, and risk context.
- Added API and regression tests for shortest-route choice, depth bounds, reverse-direction misses, self-path rejection, authentication, unobserved accounts, and currency-separated edge aggregation.
- Clarified in the UI and documentation that observed paths do not establish common control, intent, or coordination.

## Latest verified CI run

- Run: [51504877967](https://github.com/ATULPANDEYIITR/FRAIL_Financial_Fraud_Relationship_Intelligence_Network/actions/runs/51504877967)
- Commit: `6792eadf0a88a7ba62036a7f53d2cca5a942e0a9`
- Result: success across all five jobs.
- Python: 43/43 tests passed for 3.11, 3.12, and 3.13.
- Static checks: Ruff and dashboard JavaScript syntax passed.
- Container: image build and production-mode runtime smoke passed, including health, dashboard, API-key enforcement, and 16-record synthetic demo analytics.


## Additional development — v1.4.0

- Added request-body enforcement at the ASGI boundary for declared and streamed payloads, including chunked requests without Content-Length.
- Rejected malformed, duplicate, and conflicting Content-Length / Transfer-Encoding framing headers.
- Applied the existing browser security headers to middleware-generated 400 and 413 responses as well as normal responses.
- Added focused middleware tests for streamed overflow, declared overflow, exact-limit acceptance, invalid framing, and response headers.
- Corrected the stale package metadata and dashboard/README version labels; package, application, container, and test versions now target 1.4.0.
- The 1.4.0 branch is subject to GitHub Actions verification; the 1.3.0 CI results above remain historical baseline evidence.

## Additional development — proposed v1.5.0

- Reworked request-size protection to buffer and cap the request body before routing, including requests sent to endpoints that do not read bodies. Content-Length must match actual bytes.
- Added SQLite schema-version tracking and a readiness check; the service refuses a database schema version newer than the supported version.
- Added `/api/ready` and changed Docker/Compose health checks to use it.
- Added online backup, physical integrity/audit verification, and guarded restore commands. Restore stages and verifies the copy and preserves a pre-restore safety backup.
- Backup artifacts now use owner-only permissions where supported and produce a SHA-256 file digest; verification recalculates the digest.
- Docker Compose now binds to loopback by default so the application is not directly exposed on host interfaces unless an operator deliberately changes `BIND_ADDRESS`.
- Production startup now rejects `DEMO_SEED=true`, preventing synthetic sample data from entering production workspaces.
- Added `docs/DEPLOYMENT.md` with actual Compose, backup, verification, restore, upgrade, and operational boundary instructions.
- The v1.5.0 feature set passed GitHub Actions run [51912474628](https://github.com/ATULPANDEYIITR/FRAIL_Financial_Fraud_Relationship_Intelligence_Network/actions/runs/51912474628): 56/56 tests on Python 3.11, 3.12 and 3.13, Ruff, JavaScript syntax, Docker build and production smoke.

## Additional development — proposed v1.6.0

- Added a bounded, process-local fixed-window API rate limiter keyed by the client address visible to the ASGI application.
- Health and readiness probes are exempt; over-limit API requests return HTTP 429, Retry-After, and rate-limit headers.
- Added configurable RATE_LIMIT_REQUESTS and RATE_LIMIT_WINDOW_SECONDS, settings validation, non-secret /api/settings metadata, and regression/integration tests.
- Documented that this limiter is not distributed and that an internet-facing or multi-worker deployment should enforce shared limits at its ingress/API gateway.
- Added a GHCR publish job gated on a push to main and successful completion of the test, lint, and container jobs. The pull-request workflow does not publish images; no package is claimed as published before merge.
- Proposed release version aligned to 1.6.0. Code commit `9a02b1646b5453a4633a6db43725aaf9c93e0920` passed GitHub Actions run [51913491557](https://github.com/ATULPANDEYIITR/FRAIL_Financial_Fraud_Relationship_Intelligence_Network/actions/runs/51913491557): 67/67 tests on Python 3.11, 3.12 and 3.13, Ruff, JavaScript syntax, Docker build and production smoke. GHCR publication was skipped because the run was for a pull request; it is configured for validated pushes to `main` only.



## Deployment status

- The Docker Compose single-host deployment path and GHCR publication workflow are documented. No GHCR image is claimed as published before merge.
- GitHub PR #7 contains the v1.6 base; PR #8 contains the v1.7 named-user/PostgreSQL feature stacked on it. `main` remains at the existing 1.3.0 release.
- No live production host, DNS name, TLS endpoint, or persistent hosted database has been provisioned in this session. Vercel team authorization is still pending; the current SQLite architecture must not be treated as durable on a serverless filesystem.
- The v1.7 feature branch adds named-user identity and API-enforced RBAC with PostgreSQL-backed users/sessions/cases. MFA/SSO, managed encryption, data-retention controls, external audit anchoring, and independent security/privacy review remain outstanding before real financial data is handled.

## Additional development — proposed v1.7.0

- Added named-user authentication with Argon2id password hashes, SHA-256-hashed random sessions and CSRF tokens, HttpOnly/SameSite cookies, eight-hour default sessions, lockout after five failures, and session revocation on logout/password change/role change/deactivation.
- Added server-enforced admin, investigator, analyst and viewer permission checks. Analysts can create cases and update notes only on cases they created; only investigators/admins can change case status; viewers are read-only.
- Added PostgreSQL migrations and repository for users, sessions, investigation cases and a separate audit chain. SQLite continues to store transaction facts and analytics in this release.
- Added CLI commands to bootstrap the first administrator, create users and migrate legacy SQLite cases to PostgreSQL while preserving case IDs, notes, status, timestamps and transaction links.
- Added an integration-test suite against PostgreSQL and upgraded CI to run PostgreSQL services plus a named-user production smoke test.
- GitHub Actions run [51931230129](https://github.com/ATULPANDEYIITR/FRAIL_Financial_Fraud_Relationship_Intelligence_Network/actions/runs/51931230129) passed on commit `7287a59453866ca7eda037157afb31cca192fa81`: 76/76 tests on Python 3.11, 3.12 and 3.13; Ruff; dashboard JavaScript syntax; Docker build; and named-user production smoke test including PostgreSQL bootstrap, login, CSRF-protected write and rate-limit enforcement. GHCR publication was skipped as expected for a PR. No changes have been merged to main or deployed to a production host.
