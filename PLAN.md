# FRAIL implementation plan

## Definition of done

- [x] Preserve the original default-branch state on `backup-before-agent`.
- [x] Establish product scope and architecture for transaction and relationship triage.
- [x] Provide a FastAPI application with a responsive browser dashboard.
- [x] Validate transaction payloads, timestamps, amounts, currencies, identifiers, and bulk size.
- [x] Persist transactions, cases, and audit events in SQLite.
- [x] Implement explainable risk signals and account-network analytics.
- [x] Avoid aggregating monetary values across unlike currencies.
- [x] Protect analytical and mutation APIs whenever an API key is configured.
- [x] Add regression tests for risk signals, validation, access control, network, cases, audit, CSV, and served UI assets.
- [x] Add CI for Python 3.11–3.13 and Ruff linting.
- [x] Add container build and persistent deployment configuration.
- [x] Document setup, usage, configuration, deployment, risk interpretation, architecture, and limitations.
- [x] Add statistical sender-baseline deviations, temporal fan-in/fan-out bursts, rapid pass-through evidence, and linked transaction references.
- [x] Add a bounded directed shortest-path explorer with transaction-level edge evidence and currency-separated volumes.
- [x] Add weighted directed PageRank, risk-driver analysis, activity trends, concentration indices, and account-level dossiers.
- [x] Add atomic, bounded CSV import and spreadsheet-safe CSV export.
- [x] Add regression tests for advanced analytics, PageRank normalisation, statistical outliers, temporal patterns, account dossiers, and CSV atomicity.
- [x] Refresh GitHub Actions and test dependencies; add JavaScript syntax and Docker image build jobs.
- [x] Add SHA-256 hash-linked audit events, legacy database migration, and chain verification.
- [x] Add downloadable case evidence packs with independently verifiable SHA-256 digests.
- [x] Add offline verification CLI with digest, manifest, count, and digest-scope checks.
- [x] Guard linked-record dialog navigation against duplicate modal opens.
- [x] Bump app, package, container, and UI metadata to version 1.3.0.
- [x] Enforce an application-level 2 MB request-body limit against both declared and streamed bytes, including chunked requests.
- [x] Add regression tests for oversized bodies, framing errors, exact-limit requests, and consistent security headers.
- [x] Align current package, application, container, dashboard, README, changelog, and tests to version 1.4.0.
- [x] Enforce actual streamed body size before endpoint dispatch and reject Content-Length mismatches.
- [x] Track the initialized SQLite schema version and refuse unsupported future database schemas.
- [x] Add a database readiness endpoint and use it for container health checks.
- [x] Add online SQLite backup, database integrity/audit verification, and guarded restore with a safety copy.
- [x] Restrict the Compose host port to loopback by default and document explicit ingress binding overrides.
- [x] Create backup artifacts with restrictive permissions where supported and return SHA-256 file digests.
- [x] Refuse synthetic demo seeding in production mode.
- [x] Document container operations, backup, verification, recovery, and deployment acceptance limits.
- [x] Align the proposed application, package, container, dashboard, README, changelog, and tests to version 1.5.0.
- [x] Add bounded per-client fixed-window API rate limiting, 429 responses, rate headers, and health/readiness exemptions.
- [x] Add configurable rate-limit settings, configuration validation, and non-secret public settings metadata.
- [x] Document process-local limiter boundaries and upstream gateway controls.
- [x] Configure versioned GHCR image publication only after the validated workflow runs on a main-branch push.
- [x] Align the proposed application, package, container, dashboard, README, changelog, and tests to version 1.6.0.
- [x] Confirm the main-branch Actions matrix, Ruff lint, JavaScript syntax, and Docker image build pass.
- [x] Verify a clean GitHub Actions checkout, dependency installation, tests, static checks, and Docker build on the published main commit.
- [x] Run the built container in production mode and smoke-test health, dashboard, API-key enforcement, and seeded demo analytics in CI.
- [x] Verify 43 tests pass on Python 3.11, 3.12, and 3.13, with Ruff, JavaScript syntax, and Docker build successful.
- [ ] Provision and verify an actual production deployment; no hosting target or credentials were supplied.
- [ ] Create a release tag; the connected GitHub action set exposes no tag-creation operation.

## Prioritised milestones

### P0 — Safe baseline and product definition

Preserve the initial commit on a separate backup branch, inspect repository files and activity, and define the smallest coherent product scope.

### P1 — Core platform

Build SQLite transaction persistence, Pydantic validation, API routes, explainable risk rules, network aggregation, investigation workflow, and audit events; PostgreSQL now owns named users, sessions and investigation cases in production mode.

### P2 — Analyst experience

Deliver a responsive dashboard with overview metrics, transaction search and risk filters, signal-level explanations, graph exploration, case status and notes, audit history, and CSV export.

### P3 — Reliability and security

Add bounded input validation, production named-user authentication, role-based permissions, CSRF/session security, security headers, strict content security policy, safe SQL access, currency-aware rollups, tests, and CI.

### P4 — Operations and release readiness

Add Docker/Compose, environment examples, Dependabot, operator documentation, changelog, progress tracking, and final remote verification. External deployment remains conditional on an authorised hosting target and credentials.
