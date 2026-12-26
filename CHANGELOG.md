# Changelog

## 1.7.0 - 2026-12-26

### Added

- Named-user authentication backed by PostgreSQL with Argon2id password hashes, hashed server-side sessions, secure cookies, CSRF validation, eight-hour default session lifetime, and login lockout after five failures.
- Administrator-managed user creation, role changes and account activation; safeguards prevent demoting or disabling the last active administrator.
- Explicit admin, investigator, analyst and viewer permission sets, enforced at API endpoints and reflected in dashboard actions.
- PostgreSQL schema migration for users, sessions, investigation cases, case/auth audit events and an audit-chain head.
- PostgreSQL-backed investigation case CRUD, creator/updater attribution, revisions, and an idempotent migration for existing SQLite cases.
- CLI bootstrap for the first administrator, CLI user management, and a legacy-case migration command.
- PostgreSQL service and named-user production smoke test in GitHub Actions.

### Changed

- PostgreSQL now stores identity, session, investigation and case/auth audit data; transaction facts and analytics remain SQLite-backed in this release.
- Audit API combines transaction events from SQLite with identity/investigation events from PostgreSQL, and integrity verification reports each chain separately.
- Aligned application, package, Docker Compose, dashboard and tests to version 1.7.0.

### Security boundary

- No public registration, MFA, enterprise SSO, or password-reset flow is provided. This release remains a single-host application until transaction storage is moved off SQLite.

## 1.6.0 - 2026-12-26

### Added

- Configurable API fixed-window rate limiting by client address, returning HTTP 429, Retry-After, and rate-limit headers.
- Health and readiness probe exemptions and bounded client tracking for the in-process limiter.
- Public settings metadata for the configured rate limit without exposing secrets.
- Configuration validation and tests for rate-limit boundaries, per-client isolation, probe exemptions, and API integration.

### Changed

- Aligned application, package metadata, container image, dashboard, README, and tests at version 1.6.0.
- Documented the single-process scope and the need for a shared ingress/API-gateway limit in scaled deployments.
- Add a GitHub Actions GHCR publication job gated to successful main-branch pushes after the test matrix, lint, and container validation; pull requests do not publish release images.

## 1.5.0 - 2026-12-26

### Added

- Database readiness endpoint backed by SQLite connectivity and schema-version checks; container health checks now use readiness.
- SQLite schema-version tracking with `PRAGMA user_version` and a fail-closed guard against opening a database marked with a newer schema.
- Online SQLite backup, integrity/audit verification, and guarded restore utilities with a verified staging copy and pre-restore safety backup.
- Owner-only backup file permissions where supported and a SHA-256 digest in backup and verification reports.
- Loopback-only Docker Compose port binding by default, with an explicit `BIND_ADDRESS` override for controlled ingress topologies.
- Production configuration validation that refuses synthetic demo seeding when `APP_ENV=production`.
- Deployment and recovery documentation, including Docker Compose backup and restore commands.
- Regression tests for schema readiness/version guards, backup integrity, restore safeguards, audit-chain validation, and production seed configuration.

### Changed

- Request-size middleware now buffers and caps the bounded body before routing, so endpoints that do not consume request bodies cannot bypass the body limit; declared lengths must match received bytes.
- Aligned application, Python package metadata, container image, dashboard, README, and tests at version 1.5.0.

## 1.4.0 - 2026-12-26

### Added

- ASGI-level request-body enforcement that caps both declared and streamed request bytes, including chunked requests without Content-Length.
- Rejection of malformed, duplicate, or conflicting request-framing headers.
- Consistent security headers on successful responses and middleware-generated 400/413 responses.
- Regression tests for streamed payload limits, declared-size rejection, exact-limit acceptance, and request-framing validation.

### Changed

- Aligned package metadata, application, container, dashboard, README, and tests to version 1.4.0.
- Updated the threat model and deployment guidance to describe application-level streamed request-size enforcement.

## 1.3.0 - 2026-12-24

### Added

- Directed shortest-path explorer for tracing observed account-to-account transfer routes up to six hops.
- Path edge evidence showing transaction references, per-currency volume, and linked risk context.
- Bounded deterministic breadth-first search and regression tests for shortest-path selection, direction, depth, and API-key access.

### Changed

- Updated application, API, Python package, Compose image, and interface metadata to version 1.3.0.

## 1.2.0 - 2026-12-24

### Added

- SHA-256 hash-linked audit events with legacy SQLite migration, chain verification API, and dashboard verification control.
- Investigation evidence packs with case facts, direct transaction records, linked pass-through records, bounded account profiles, graph evidence, relevant audit events, and a canonical SHA-256 digest.
- UI download for case evidence packs and independent digest-recalculation regression tests.
- Dependency-free offline evidence-pack verification utility, including manifest count and digest-scope validation.
- Regression guard against reopening the active transaction details dialog when following related evidence references.
- Documentation for the integrity boundary: the chain and evidence digest are not externally signed or anchored.


### Changed

- Aligned application, API, Python package, Compose image, and interface metadata to version 1.2.0.
- Updated the threat model and architecture to reflect hash-linked audit storage and case evidence snapshots.

## 1.1.0 - 2026-12-24

### Added

- Advanced analytics API and browser workspace for UTC transaction trends, risk-driver decomposition, weighted directed PageRank, flow motifs, and HHI concentration.
- Account dossier endpoint with inbound/outbound summaries, counterparties, per-currency exposure, signal occurrence, and recent records.
- Temporal fan-in/fan-out burst detection and rapid pass-through signals with linked inbound transaction references.
- Robust sender amount outlier detection using median absolute deviation after five prior same-currency observations.
- Atomic, strict CSV import with row-level validation, 2 MB and 500-row limits, and audit attribution.
- CSV formula-injection mitigation for exported string fields.
- Expanded tests for intelligence calculations, account dossiers, CSV import/export, and dashboard behaviour.
- Updated test-client dependency to httpx2, refreshed GitHub Actions to Node 24-compatible releases, and added JavaScript syntax and container-build CI checks.

## 1.0.0 - 2026-12-24

### Added

- FastAPI service and responsive financial-intelligence dashboard.
- SQLite persistence for transactions, investigation cases, and audit events.
- Explainable deterministic risk scoring for high-value transfers, velocity, new relationships, round amounts, circular paths, and recipient connectivity.
- Directed account relationship graph and connected-component metrics.
- Transaction filtering, signal-level explanation view, bulk JSON ingestion, and CSV export.
- Case creation, status lifecycle, editable analyst notes, and audit events.
- API-key access checks, production fail-closed configuration, Pydantic validation, request-size guard, and security headers.
- GitHub Actions matrix testing and Ruff linting.
- Docker image and hardened Docker Compose deployment configuration.
- Project plan, progress record, architecture guide, threat model, and security policy.

### Notes

- All bundled demonstration transactions use synthetic account identifiers and values.
- Risk scores are analyst-prioritisation heuristics, not findings of fraud or validated model predictions.
- No external hosting provider or paid production resource is provisioned.
- SQLite persistence requires operator-managed backups and is intended for a small demonstration workload.
