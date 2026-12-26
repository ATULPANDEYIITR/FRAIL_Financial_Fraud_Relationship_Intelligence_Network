# Threat model and security boundaries

## Assets

Transaction metadata, account relationship information, investigation notes, audit events, deployment secrets, and database backups.

## Trust boundaries

- Browser to API over HTTP(S).
- API process to SQLite transaction database and PostgreSQL identity/investigation database.
- Container to host and reverse-proxy ingress.
- Repository CI to GitHub Actions runners and dependency registries.

## Controls in this release

- Pydantic validation rejects malformed identifiers, invalid and non-finite amounts, invalid currencies, timezone-naive timestamps, unexpected fields, and oversized bulk lists.
- CSV import is UTF-8 only, checks a strict header allowlist, validates every row before inserting any row, and has 2 MB / 500-row caps.
- CSV export prefixes spreadsheet formula-triggering channel values with an apostrophe.
- SQL access uses parameter binding; user input is not interpolated into SQL statements.
- An ASGI middleware rejects declared request bodies above 2 MB and counts actual streamed bytes, so chunked or lengthless requests are also capped before endpoint processing. Invalid, duplicate, or conflicting request-framing headers are rejected.
- API paths are protected by a bounded, process-local per-client fixed-window rate limiter. Rejections return HTTP 429 and retry metadata; health/readiness endpoints are exempt.
- Named-user mode uses Argon2id password hashes, opaque random session/CSRF tokens stored only as SHA-256 hashes, HttpOnly/SameSite session cookies, per-request database session validation, and explicit role-to-permission checks.
- State-changing requests require a CSRF token that matches the session-backed token hash. Login failure lockout starts after five failed passwords and lasts 15 minutes.
- Administrator-managed roles are admin, investigator, analyst and viewer. There is no public self-registration. The last active administrator cannot be demoted or deactivated.
- Existing shared API-key access remains only for local/development compatibility. Production configuration requires AUTH_ENABLED=true, PostgreSQL and DEMO_SEED=false.
- The browser uses same-origin requests and escapes server-provided text before inserting it into HTML.
- Security headers include a restrictive content security policy, frame denial, MIME-sniffing protection, and a restrictive referrer policy.
- CORS defaults to local development origins. Named-user mode enables credentialed CORS only for explicitly configured origins, rejects wildcard origins, and requires the CSRF header for unsafe requests.
- The container runs as a non-root user, drops Linux capabilities, uses a read-only root filesystem, and stores mutable data in a named volume.
- Production startup rejects demo seeding, preventing synthetic sample records from being silently mixed into a production workspace.
- The readiness endpoint checks SQLite connectivity/schema and PostgreSQL schema plus an active administrator when named-user mode is enabled; the container health check uses readiness.
- Online database backups use SQLite's backup API; verification checks physical integrity, foreign keys, schema compatibility, and audit-chain continuity. Restore stages and verifies a copy and preserves a pre-restore safety backup.
- Git ignores environment files and local database files.
- Audit events are linked through SHA-256 previous-event hashes, with a verifier and migration for legacy rows.
- Case evidence packs include a SHA-256 digest of the canonical evidence object, allowing recipients to detect changes when they retain the expected digest separately.

## Important residual risks

- The legacy shared API key remains available only for local/development compatibility; it grants the same broad local role to every holder and is not used by the production Compose profile.
- The built-in rate limiter is process-local and is not shared between workers or hosts; use an ingress/API gateway for distributed limits. Per-user roles are implemented, but the system does not provide MFA, enterprise SSO, tenant isolation, or identity-provider lifecycle management.
- The audit chain detects edits to retained events when the trusted terminal hash is known. It is not externally anchored or immutable; a database operator can rewrite the entire chain or remove its tail and recompute hashes.
- Case evidence digests are not digital signatures. A recipient must preserve the digest separately; an attacker able to replace both the evidence file and its manifest can create a new matching digest. The offline verifier recalculates the digest but cannot establish who created the pack.
- Transaction records and analysis remain SQLite-backed in this release; this is still a single-host deployment even though identity and case records use PostgreSQL. Do not horizontally scale or deploy serverless until transaction storage is migrated to a shared database.
- PostgreSQL credentials are supplied by Compose environment interpolation in the reference deployment; use a secret manager/Docker secrets for hardened environments. Backups retained only on the same host/volume do not protect against host or volume loss; off-host copies and tested restore procedures remain operator responsibilities.
- The rules are heuristics and may produce false positives and false negatives. They have no validated predictive-performance claim.
- The app does not implement MFA, enterprise SSO, self-service password reset, encryption at rest, customer-data retention/deletion workflows, external key management, or regulatory controls.
- A compromised browser session can still be abused by script executing on the trusted origin, even though the session cookie is HttpOnly; the readable CSRF cookie is not an authentication credential.
- The application enforces the 2 MB limit against both declared and actually received request bytes. Reverse proxies should also enforce an ingress limit as defence in depth.

## Required controls before real-data use

Complete a formal threat assessment and privacy review; add MFA/enterprise SSO where required; apply encryption and managed key rotation; define retention, deletion, and backup controls; anchor audit terminal hashes in an independent append-only system or trusted timestamping/signing service; validate data provenance and lawful use; conduct independent application and infrastructure security testing; and establish an analyst governance process for alert review and decisions.
