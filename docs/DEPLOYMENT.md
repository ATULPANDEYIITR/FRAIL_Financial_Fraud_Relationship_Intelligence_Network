# Deployment, operations, backup, and recovery

## Supported deployment shape

FRAIL is a single-service FastAPI application with a local SQLite database and static browser assets. The supported container deployment is one application instance on one host with a persistent volume mounted at `/app/data`.

Do not deploy this SQLite build as a horizontally scaled serverless application or run multiple hosts against one SQLite file. A hosted multi-instance deployment requires a shared database adapter (for example, PostgreSQL), explicit migrations, and deployment-specific concurrency testing.

## Production preflight

Before starting the service:

1. Use a supported Docker Engine and Docker Compose release.
2. Create a persistent, access-controlled volume or host mount for `/app/data`.
3. Generate a unique API key with at least 32 characters and store it in a secret manager.
4. Set `APP_ENV=production` and `DEMO_SEED=false`.
5. Restrict `CORS_ORIGINS` to exact browser origins. Leave it empty for same-origin dashboard usage.
6. Put the service behind a TLS-terminating reverse proxy or managed ingress.
7. Restrict network access to the ingress and administrators.
8. Configure off-host, encrypted backups and test a restore before relying on the service.

Production startup fails closed when the API key is missing or weak, or when demo seeding is enabled. Synthetic demo data is intended only for development and controlled demonstrations.

## Start with Docker Compose

PowerShell:

```powershell
$env:API_KEY = (python -c "import secrets; print(secrets.token_urlsafe(48))")
$env:DEMO_SEED = "false"
docker compose up --build -d
docker compose ps
docker compose logs --tail 100 frail
```

Linux / macOS:

```bash
export API_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
export DEMO_SEED=false
docker compose up --build -d
docker compose ps
docker compose logs --tail 100 frail
```

The service binds to `127.0.0.1:8000` by default and is not directly exposed on the host network. Set `PORT` to change the host port. Set `BIND_ADDRESS=0.0.0.0` only when an ingress container or remote proxy requires it; use an isolated Docker network and host firewall rules. The named `frail-data` volume stores the SQLite file and local backup artifacts.

## Published container image

After a reviewed release is merged into main, the CI workflow publishes a versioned image to GitHub Container Registry only after the Python matrix, Ruff, JavaScript syntax, Docker build, and production smoke checks succeed. Pull requests do not publish images.

For the v1.6.0 release, the expected image reference is:

```text
ghcr.io/atulpandeyiitr/frail_financial_fraud_relationship_intelligence_network:1.6.0
```

Confirm that the package exists and check its visibility under the repository owner's GitHub Packages. If the package is private, authenticate with a token that has read:packages before pulling it.

```bash
docker pull ghcr.io/atulpandeyiitr/frail_financial_fraud_relationship_intelligence_network:1.6.0
docker volume create frail-data
export API_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
docker run --detach --name frail-app \
  --publish 127.0.0.1:8000:8000 \
  --env APP_ENV=production \
  --env DATABASE_PATH=/app/data/frail.sqlite3 \
  --env DEMO_SEED=false \
  --env API_KEY="$API_KEY" \
  --env RATE_LIMIT_REQUESTS=120 \
  --env RATE_LIMIT_WINDOW_SECONDS=60 \
  --volume frail-data:/app/data \
  --read-only \
  --tmpfs /tmp:size=16m,noexec,nosuid \
  --security-opt no-new-privileges:true \
  --cap-drop ALL \
  ghcr.io/atulpandeyiitr/frail_financial_fraud_relationship_intelligence_network:1.6.0
```

This command binds the HTTP listener to host loopback. Put a TLS-terminating reverse proxy in front of it. Do not expose the container port directly to the internet. The image is not considered published until a successful main-push workflow has completed and the package can be pulled from GHCR.

## Liveness and readiness

- `GET /api/health` is a lightweight liveness endpoint.
- `GET /api/ready` verifies that SQLite responds and that the required FRAIL tables and schema version are present. It returns HTTP 503 if the application is not ready.

Docker and Compose health checks use `/api/ready`. Both routes are intentionally public and return no transaction or secret data.

## API rate limiting

The application applies a configurable fixed-window limit to /api/* requests based on the client address seen by the ASGI server. Defaults are 120 requests per 60 seconds per client address. /api/health and /api/ready are exempt so orchestration probes can continue to run. Rejected requests return HTTP 429 with Retry-After and X-RateLimit-* headers. /api/settings reports the configured limit without disclosing secrets.

This limiter is intentionally process-local and bounded in memory. It is suitable only as a basic abuse control for the documented single-process deployment. Counts reset on process restart and are not shared across multiple workers or hosts. Keep a stricter per-client limit at the reverse proxy/API gateway for internet-facing deployments, especially when a proxy makes multiple users appear to the app as one source address.

## Database backup

The backup script uses SQLite's online backup API. It captures a consistent database snapshot, including committed data in WAL mode, without manually copying the main database and sidecar files. Backup files are created with owner-only permissions where supported, and both backup and verification reports include the SQLite file's SHA-256 digest. Preserve that digest separately.

Create a backup on a development host:

```bash
python scripts/backup_database.py
```

Verify a selected backup:

```bash
python scripts/verify_database.py data/backups/frail-YYYYMMDDTHHMMSSZ.sqlite3
```

Create a backup inside the Compose volume:

```bash
docker compose exec frail python scripts/backup_database.py
docker compose exec frail python scripts/verify_database.py /app/data/backups/NAME.sqlite3
```

The verifier reports SQLite integrity, foreign-key errors, schema compatibility, and the retained SHA-256 audit chain. A physically valid backup with an invalid audit chain is not treated as a normal verified backup. Backups stored only on the same host or volume do not protect against host or volume loss. Copy verified backups to a separately controlled off-host destination and protect them with encryption and access controls.

## Database restore

A restore replaces the current SQLite file. Stop all application instances that can access the target database first.

For a local development database:

```bash
python scripts/restore_database.py \
  --source data/backups/NAME.sqlite3 \
  --target data/frail.sqlite3 \
  --replace \
  --confirm RESTORE
```

For Docker Compose, ensure the backup file is already accessible inside the persistent volume:

```bash
docker compose stop frail
docker compose run --rm --no-deps frail python scripts/restore_database.py \
  --source /app/data/backups/NAME.sqlite3 \
  --target /app/data/frail.sqlite3 \
  --replace \
  --confirm RESTORE
docker compose up -d
```

The restore process verifies the source, stages and verifies a copy, creates a pre-restore safety backup when the target exists, and atomically replaces the target. Existing targets require both `--replace` and the exact confirmation value `RESTORE`.

The `--allow-invalid-audit` option is a forensic-only override for a physically sound database whose audit chain is already broken. It does not repair the chain or establish provenance. Do not use it for routine service recovery. Preserve the invalid source separately and investigate it.

## Upgrade procedure

1. Verify the currently deployed service and capture a database backup.
2. Copy the backup off-host and verify that copy.
3. Review the release notes and environment changes.
4. Pull/build the new image and run the CI checks for the exact release commit.
5. Stop the prior service before any restore or manual database operation.
6. Start the new service and wait for `/api/ready` to return HTTP 200.
7. Check the dashboard, authenticated summary, import/export, investigations, and audit verification.
8. Keep the pre-upgrade backup until the new release has been accepted.

SQLite schema initialization is idempotent, tracks the application schema in `PRAGMA user_version`, upgrades the legacy audit columns, and refuses to start against a database schema newer than the application supports. Always keep a verified backup before upgrading.

## Operational limits and acceptance boundary

This deployment shape is appropriate for a small, single-host analyst demonstration using synthetic or otherwise approved low-risk data. It is not a bank integration, multi-tenant platform, high-availability architecture, or certified fraud-decision system.

Before any sensitive financial data is considered, FRAIL still requires individual user identity, role-based access, MFA or enterprise SSO, per-user authorisation and audit attribution, rate limiting, managed encryption and key rotation, formal retention/deletion controls, independent audit anchoring, a privacy/legal review, and independent security testing. Risk scores remain explainable heuristic triage indicators and must not be used as automated adverse decisions.

No production hosting account, domain, database service, API integration, or paid infrastructure is provisioned by this repository. A live deployment must be created in an authorised hosting account with persistent storage, managed secrets, TLS, backups, and monitoring.
