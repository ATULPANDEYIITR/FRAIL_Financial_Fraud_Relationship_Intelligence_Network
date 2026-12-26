# Deployment, named users, PostgreSQL investigations, backup, and recovery

## Supported deployment boundary

FRAIL v1.7 uses two persistent stores:

- SQLite stores transaction facts, transaction audit events, and continues to back the current analysis and network computations.
- PostgreSQL stores named users, hashed sessions/CSRF tokens, investigation cases, and user/case audit events.

The documented Compose topology is one application instance on one host with persistent SQLite and PostgreSQL volumes. It is not yet a multi-host or horizontally scaled deployment: transaction persistence and analysis remain SQLite-backed. Do not run multiple FRAIL app instances against the same SQLite file or deploy this build as a serverless app.

## Production preflight

Before starting the service:

1. Use supported Docker Engine and Docker Compose releases.
2. Generate a strong random PostgreSQL password and keep it in a secret manager or protected runtime environment.
3. Set DEMO_SEED=false. Compose enables AUTH_ENABLED=true and points the app at its PostgreSQL service.
4. Start PostgreSQL, bootstrap the first administrator, and migrate legacy SQLite cases if upgrading from v1.6.
5. Put the app behind a TLS-terminating reverse proxy or managed ingress. Production session cookies are Secure and should be accessed over HTTPS.
6. Restrict inbound access to the ingress; the app binds to host loopback by default and PostgreSQL has no published host port.
7. Configure off-host, encrypted backups for both data stores and test restoration.
8. Set CORS_ORIGINS only to exact trusted browser origins. Same-origin dashboard access does not need a CORS entry.

Production configuration refuses to start without AUTH_ENABLED=true, a PostgreSQL DATABASE_URL, and DEMO_SEED=false. The application does not create a default user or allow public self-registration. The shared API_KEY is a local/development compatibility option and is not used by this production Compose profile.

## Start PostgreSQL and bootstrap the first administrator

Copy .env.example to .env if you prefer Compose to load the variables from a file. Keep that file out of Git and restrict its filesystem permissions. Alternatively, set DB_PASSWORD in the current shell before running Compose commands.

Linux / macOS:

```bash
export DB_PASSWORD="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export DEMO_SEED=false
docker compose up -d postgres

docker compose run --build --rm --no-deps frail \
  python scripts/manage_user.py create-admin \
  --username frail-admin \
  --display-name "FRAIL Administrator"
```

Windows PowerShell:

```powershell
$env:DB_PASSWORD = (python -c "import secrets; print(secrets.token_hex(32))")
$env:DEMO_SEED = "false"
docker compose up -d postgres

docker compose run --build --rm --no-deps frail `
  python scripts/manage_user.py create-admin `
  --username frail-admin `
  --display-name "FRAIL Administrator"
```

The command prompts for the initial password and confirmation; the password is not placed in command arguments. The CLI refuses to create a second active administrator. Do not commit DB_PASSWORD or pass a real user password on a shell command line.

When upgrading from v1.6, migrate any previously saved SQLite cases after bootstrapping the administrator:

```bash
docker compose run --rm --no-deps frail python scripts/migrate_legacy_cases.py
```

The migration is idempotent. It preserves case IDs, title, status, risk score, transaction ID links, notes, and timestamps. It attributes migrated cases to the first active PostgreSQL administrator and writes a migration audit event. Original SQLite rows are not deleted. If there are no existing cases, the migration reports zero migrated cases.

Start the FRAIL application after the PostgreSQL schema and administrator exist:

```bash
docker compose up --build -d frail
docker compose ps
docker compose logs --tail 100 frail
```

Check the service:

- GET /api/health checks application and SQLite liveness.
- GET /api/ready checks the SQLite schema and, in named-user mode, PostgreSQL schema plus the presence of at least one active administrator. It returns HTTP 503 until an administrator exists.
- Open the dashboard through the HTTPS reverse-proxy URL and sign in with the named administrator account.

## Create and administer named users

An administrator can open **User administration** in the dashboard to create accounts, assign roles, change roles, and enable/disable users. The same operations can be performed from the app container:

```bash
docker compose run --rm --no-deps frail python scripts/manage_user.py create-user \
  --username investigator-01 \
  --display-name "Investigator One" \
  --role investigator

docker compose run --rm --no-deps frail python scripts/manage_user.py list-users
```

The CLI prompts for passwords. Passwords are Argon2id-hashed, must be at least 12 characters, and are never returned by the user-list API or CLI. The roles are admin, investigator, analyst, and viewer. See [Named users and role permissions](IDENTITY_AND_RBAC.md) for the complete permission matrix, session security, CSRF behavior, and recovery boundaries.

## Session and browser security

Session tokens are opaque random values; PostgreSQL stores only SHA-256 token digests. The browser session cookie is HttpOnly, SameSite=Strict, Secure in production, and defaults to eight hours. A separate readable CSRF cookie is matched against the X-CSRF-Token header and the stored CSRF hash for state-changing requests. Five failed password attempts trigger a 15-minute account lock. Logout revokes the server-side session; password change revokes other sessions; disabling an account or changing its role revokes active sessions.

No MFA, enterprise SSO, self-service password reset, or email verification is implemented in this release. Plan a controlled administrative recovery procedure for administrator account loss.

## Published container image

After a reviewed v1.7.0 release is merged into main, the CI workflow is configured to publish the versioned image to GitHub Container Registry only after the Python 3.11/3.12/3.13 matrix, PostgreSQL integration tests, Ruff, JavaScript syntax, Docker build, and named-user production smoke checks pass. Pull requests do not publish images.

Expected image reference:

```text
ghcr.io/atulpandeyiitr/frail_financial_fraud_relationship_intelligence_network:1.7.0
```

Confirm that the package exists and check its visibility under the repository owner's GitHub Packages before pulling. No published image is claimed until the post-merge workflow succeeds.

The reference Compose build is the preferred deployment path because it configures both stores, persistent volumes, internal PostgreSQL networking, loopback binding, and readiness health checks together.

## Liveness and readiness

- GET /api/health returns lightweight liveness status.
- GET /api/ready checks SQLite connectivity and schema version; with AUTH_ENABLED=true it also checks PostgreSQL migrations and that an active administrator exists.
- Orchestration health checks use /api/ready.

Health/readiness routes are public and disclose no transaction contents, passwords, or connection strings.

## Backup both data stores

A PostgreSQL backup does not include the SQLite transaction store. A SQLite backup does not include users, sessions, investigation cases or PostgreSQL case/auth audit events. Back up both stores and preserve their recovery point together.

Stop application writes before creating a coordinated pair of backups:

```bash
mkdir -p backups
docker compose stop frail
docker compose exec -T postgres pg_dump -U frail -d frail -Fc > backups/frail-postgres.dump
docker compose run --rm --no-deps frail python scripts/backup_database.py
docker compose up -d frail
```

Verify the PostgreSQL archive can be read:

```bash
docker compose exec -T postgres pg_restore --list < backups/frail-postgres.dump
```

The SQLite backup is written under the persistent app volume at /app/data/backups. Verify it and preserve the reported SHA-256 digest separately:

```bash
docker compose run --rm --no-deps frail python scripts/verify_database.py /app/data/backups/NAME.sqlite3
```

Copy the PostgreSQL dump and SQLite backup to a separate, access-controlled, encrypted off-host destination. Do not retain the only backups in the same Docker host or volumes.

## Recovery

Stop the FRAIL app before restoring. Preserve the current PostgreSQL and SQLite stores before overwriting either. Restore to a coordinated recovery point because cases link to transaction IDs that remain in SQLite.

PostgreSQL restore example (destructive to the target database):

```bash
docker compose stop frail
docker compose exec -T postgres pg_restore -U frail -d frail --clean --if-exists < backups/frail-postgres.dump
```

Restore the matching SQLite backup using the documented guarded restore script, then restart FRAIL:

```bash
docker compose run --rm --no-deps frail python scripts/restore_database.py \
  --source /app/data/backups/NAME.sqlite3 \
  --target /app/data/frail.sqlite3 \
  --replace --confirm RESTORE
docker compose up -d frail
```

Test both restores in a separate environment before relying on this procedure. Keep the pre-restore safety copies until the restored system has been verified.

## Upgrade procedure

1. Back up PostgreSQL and SQLite to the same recovery point; copy both off-host.
2. Verify the PostgreSQL archive and SQLite backup.
3. Review release notes, migrations and environment changes.
4. Build/run the exact release commit and complete the CI checks.
5. Stop the app before database migration or restoration operations.
6. Run PostgreSQL migrations, bootstrap the first administrator if the store is new, and migrate legacy cases if upgrading from SQLite-only investigations.
7. Start FRAIL and wait for /api/ready to return HTTP 200.
8. Verify login, user roles, transaction reads/writes, case creation/update, evidence export, audit integrity for both stores, and the dashboard.
9. Keep pre-upgrade backups until the new version is accepted.

## Operational limits and acceptance boundary

This release is a single-host analyst workspace with named users and PostgreSQL-backed investigations. Transaction facts and analytics remain SQLite-backed. It is not a multi-tenant bank integration, high-availability architecture, or certified fraud-decision system. The built-in rate limiter remains process-local; apply shared per-user/per-IP limits at a trusted gateway for internet-facing deployments.

Before real financial data is considered, complete independent application and infrastructure security testing; determine MFA/SSO requirements; add managed encryption and key rotation; define retention/deletion and incident-response controls; externally anchor audit digests if required; and obtain legal, privacy, and data-governance approval. FRAIL's deterministic scores remain analyst triage indicators and must not be used as automated adverse decisions.

No production hosting account, DNS name, TLS endpoint, or paid infrastructure is provisioned by this repository.
