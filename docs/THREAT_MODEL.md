# Threat model and security boundaries

## Assets

Transaction metadata, account relationship information, investigation notes, audit events, deployment secrets, and database backups.

## Trust boundaries

- Browser to API over HTTP(S).
- API process to SQLite database and persistent volume.
- Container to host and reverse-proxy ingress.
- Repository CI to GitHub Actions runners and dependency registries.

## Controls in this release

- Pydantic validation rejects malformed identifiers, invalid and non-finite amounts, invalid currencies, timezone-naive timestamps, unexpected fields, and oversized bulk lists.
- CSV import is UTF-8 only, checks a strict header allowlist, validates every row before inserting any row, and has 2 MB / 500-row caps.
- CSV export prefixes spreadsheet formula-triggering channel values with an apostrophe.
- SQL access uses parameter binding; user input is not interpolated into SQL statements.
- Requests with a declared `Content-Length` above two megabytes are rejected. Chunked requests without a declared length require an ingress request-size limit; schema and batch-size validation remain in force.
- API-key checks protect analytical and mutation routes when configured. Production mode refuses to start without an API key of at least 32 characters.
- The browser uses same-origin requests and escapes server-provided text before inserting it into HTML.
- Security headers include a restrictive content security policy, frame denial, MIME-sniffing protection, and a restrictive referrer policy.
- CORS defaults to explicit local development origins and does not allow credentialed cross-origin requests.
- The container runs as a non-root user, drops Linux capabilities, uses a read-only root filesystem, and stores mutable data in a named volume.
- Git ignores environment files and local database files.

## Important residual risks

- The shared API key is not individual identity or role-based access control. Anyone holding the key has the same access.
- There is no rate limiter, account-level authorisation, MFA, tenant isolation, or multi-user session management.
- The audit log is application-level and can be modified by an operator with database write access. It is not tamper-evident or independently retained.
- SQLite is a single-host storage choice and does not provide a high-availability deployment architecture.
- The rules are heuristics and may produce false positives and false negatives. They have no validated predictive-performance claim.
- The app does not implement encryption at rest, customer-data retention/deletion workflows, external key management, or regulatory controls.
- A compromised browser session can expose the session-scoped API key to script executing on that origin.
- The application limit checks declared content length for general requests; the CSV route also checks actual bytes after reading. Reverse proxies must enforce actual request-body limits for chunked or otherwise lengthless requests.

## Required controls before real-data use

Complete a formal threat assessment and privacy review; integrate an enterprise identity provider and role-based access policies; apply encryption and managed key rotation; define retention, deletion, and backup controls; make audit logs tamper-evident; validate data provenance and lawful use; conduct independent application and infrastructure security testing; and establish an analyst governance process for alert review and decisions.
