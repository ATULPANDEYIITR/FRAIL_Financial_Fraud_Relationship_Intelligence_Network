# Security policy

## Supported scope

Security issues in the current `main` branch are in scope. FRAIL is a demonstration application and is not certified or approved for handling regulated financial information.

## Reporting a vulnerability

Please do not publish credentials, transaction data, customer identifiers, or exploit details in a public issue. Use GitHub's private vulnerability reporting feature when it is enabled for this repository. Otherwise, contact the repository maintainer through a private channel.

Include the affected commit or version, impact, reproduction conditions, and a safe proof of concept. Do not include real financial or personal data. Avoid destructive tests against shared or public deployments.

## Deployment guidance

- Set `APP_ENV=production` and a strong, unique `API_KEY` of at least 32 characters.
- Terminate TLS at a trusted ingress and restrict inbound network access.
- Store secrets in a deployment secret manager, never in Git or a public CI log.
- Apply request-body limits at the reverse proxy as well as the application.
- Use persistent, access-controlled storage for SQLite and protect backups.
- Do not expose database files, debug endpoints, logs, or backups publicly.
- Review authentication, authorisation, privacy, retention, audit integrity, and incident response before real data is considered.

The built-in API key is a shared access gate, not a replacement for per-user identity, role-based access control, or an enterprise identity provider.
