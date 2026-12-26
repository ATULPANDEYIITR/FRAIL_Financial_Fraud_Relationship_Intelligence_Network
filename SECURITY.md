# Security policy

## Supported scope

Security issues in the current `main` branch are in scope. FRAIL is a demonstration application and is not certified or approved for handling regulated financial information.

## Reporting a vulnerability

Please do not publish credentials, transaction data, customer identifiers, or exploit details in a public issue. Use GitHub's private vulnerability reporting feature when it is enabled for this repository. Otherwise, contact the repository maintainer through a private channel.

Include the affected commit or version, impact, reproduction conditions, and a safe proof of concept. Do not include real financial or personal data. Avoid destructive tests against shared or public deployments.

## Deployment guidance

- Set `APP_ENV=production`, `AUTH_ENABLED=true`, a PostgreSQL `DATABASE_URL`, and `DEMO_SEED=false`. Production does not use the legacy shared API key.
- Terminate TLS at a trusted ingress and restrict inbound network access.
- Docker Compose binds the service to loopback by default; change `BIND_ADDRESS` only when an ingress on another host/container network requires it, and enforce firewall rules.
- Database backup files are created with owner-only permissions where supported and report a SHA-256 digest; preserve the digest independently from the backup.
- Store secrets in a deployment secret manager, never in Git or a public CI log.
- The application enforces a 2 MB request-body limit against both Content-Length and streamed bytes. Apply a matching or stricter request-body limit at the reverse proxy as defence in depth.
- API requests have a bounded, per-client, in-process rate limit by default. Use reverse-proxy/API-gateway rate limits for internet-facing services and any multi-worker or multi-host deployment; the built-in counters reset on restart and are not shared.
- Use persistent, access-controlled volumes for SQLite and PostgreSQL; back up both stores under a coordinated recovery procedure.
- Do not expose database files, debug endpoints, logs, or backups publicly.
- Named-user mode provides admin, investigator, analyst and viewer roles, Argon2id password hashes, revocable server-side sessions and CSRF validation. It does not yet provide MFA, enterprise SSO, or self-service password reset.
- Review authentication, authorisation, privacy, retention, audit integrity, and incident response before real data is considered.
- Retain periodic audit terminal hashes outside the SQLite database if independent tamper detection is required.
- Treat case evidence JSON as an unsigned snapshot; independently recalculate its SHA-256 digest after export and preserve the file and digest under a controlled evidence process.

The legacy shared API key remains for local/development compatibility only. It is not used by the production Compose profile. Named-user authentication and role checks are implemented, but MFA and enterprise identity-provider integration remain outstanding.

SQLite transaction events and PostgreSQL identity/investigation events use separate audit hash chains. They are tamper-detection aids, not immutable or externally witnessed storage. An operator with database write privileges can rewrite the retained chain or truncate its tail. SHA-256 evidence digests detect accidental or unsophisticated changes only when the expected digest is preserved separately; no private-key signature is generated.
