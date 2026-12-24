# FRAIL implementation plan

## Definition of done

- [x] Preserve the original default-branch state before implementation.
- [x] Establish the product scope and architecture for transaction and relationship triage.
- [x] Provide a working FastAPI application with a browser dashboard.
- [x] Validate transaction payloads, timestamps, amounts, currencies, account identifiers, and bulk size.
- [x] Persist transactions, cases, and audit records in SQLite.
- [x] Implement explainable risk signals and account-network analytics.
- [x] Avoid aggregating monetary values across unlike currencies.
- [x] Protect analytical and write APIs whenever an API key is configured.
- [x] Add unit/API tests for risk signals, validation, access control, network output, cases, audit, and CSV export.
- [x] Add CI for supported Python versions and linting.
- [x] Add container build and persistent deployment configuration.
- [x] Document setup, usage, configuration, risk interpretation, architecture, and limitations.
- [ ] Verify a fresh Git clone, install, build, and test from README instructions using the published repository state.
- [ ] Confirm GitHub Actions CI completes successfully on the default branch.
- [ ] Provision and verify an actual production deployment (requires a hosting target and secrets).
- [ ] Create a release tag (tag-creation operation is not available in the connected GitHub toolset).

## Milestones

### P0 — Safe baseline and product definition

Preserve the initial commit on a separate backup branch, inspect all tracked files and repository activity, and define the smallest coherent product scope.

### P1 — Core platform

Build the SQLite data layer, Pydantic validation, API surface, explainable risk engine, network aggregation, case workflow, and audit events.

### P2 — Analyst experience

Deliver a responsive, accessible dashboard with overview metrics, transaction filtering, graph exploration, case status management, audit inspection, and CSV export.

### P3 — Reliability and security

Add bounded request validation, API-key access checks, security headers, safe query handling, currency-aware totals, automated tests, and CI.

### P4 — Operations and release readiness

Add Docker/Compose, environment examples, operational docs, changelog, progress tracking, and final remote verification. External deployment remains conditional on an authorised hosting target and credentials.
