# FRAIL

**Financial Fraud Relationship Intelligence Network** is an explainable transaction-triage and account-relationship workspace. It combines a FastAPI service, SQLite transaction analytics, PostgreSQL-backed named users and investigations, a deterministic rules engine, and a responsive browser dashboard.

> **Important:** FRAIL is an engineering demonstration and analyst-support tool. Its heuristic scores are not proof of fraud, a regulatory finding, a credit decision, or a substitute for a trained investigator. Bundled records are synthetic. Do not upload personal, bank, cardholder, or other sensitive customer data to an unreviewed deployment.

## Current version

The application, Python package, and proposed container image are aligned at **1.7.0**.

## Product capabilities

- **Operational overview:** transaction counts, flagged activity, currency-aware high-risk exposure, risk distribution, account counts, and a network preview.
- **Transaction explorer:** search by account, channel, or transaction identifier; filter by risk band; inspect individual signal names, point contributions, and explanations.
- **Relationship intelligence:** directed account-to-account links, connected-component metrics, recipient connectivity, weighted PageRank, and account-level dossiers.
- **Advanced analytics:** UTC activity trends, explainable risk-driver decomposition, sender-count and per-currency volume concentration (HHI), temporal flow motifs, and account profiles with counterparties and recent activity.
- **Temporal detection:** robust median/MAD sender-baseline outliers, rolling fan-in/fan-out bursts, and rapid pass-through signals linked to the earlier transaction references.
- **Explainable triage:** deterministic rules for high-value transfers, sender velocity, new sender/receiver relationships, round amounts, short circular paths, and highly connected recipients.
- **Investigation management:** group known transactions, create case notes, update notes as work progresses, and track open, investigating, and closed states.
- **Named-user security:** Argon2id passwords, server-side revocable sessions, CSRF protection, login throttling/lockout, administrator-managed users, and role-based permissions.
- **PostgreSQL investigations:** persistent users, sessions, investigation cases, and case/auth audit events in PostgreSQL, while existing transaction ingestion and analytics remain on SQLite in this release.
- **Audit integrity:** separate SHA-256 hash-linked SQLite transaction and PostgreSQL identity/investigation audit chains, legacy-chain migration, a combined audit view, and per-store integrity verification. Neither chain is externally anchored.
- **Case evidence packs:** downloadable JSON case snapshots containing direct and linked transactions, account context, graph evidence, relevant audit entries, and a reproducible SHA-256 digest.
- **Ingestion and export:** atomic, validated UTF-8 CSV ingestion (up to 500 rows / 2 MB), bulk JSON ingestion, and spreadsheet-safe CSV export with risk scores and signal codes.
- **Operational controls:** production named-user enforcement, disabled demo seeding in production, streamed request-body caps, readiness checks, schema-version guards, SQLite and PostgreSQL backup/recovery guidance, container deployment, and CI.
- **Abuse protection:** configurable per-client API rate limiting with HTTP 429 responses, Retry-After and rate-limit headers; health and readiness probes are exempt.

## Technology

| Layer | Implementation |
| --- | --- |
| API | Python 3.11+, FastAPI, Pydantic v2 |
| Persistence | SQLite transaction store + PostgreSQL identity/investigation store, parameterized queries, indexes |
| Risk analysis | Deterministic, explainable Python rules |
| Relationship analysis | In-memory directed graph and connected-component traversal |
| Interface | Static HTML, CSS, vanilla JavaScript |
| Tests | pytest and FastAPI TestClient |
| Packaging | Docker and Docker Compose |
| CI | GitHub Actions, Python 3.11 / 3.12 / 3.13, Ruff |

No JavaScript package manager or frontend compilation step is required.

## Quick start

### 1. Create a Python environment

**Windows PowerShell**

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
```

**Linux / macOS**

```bash
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
```

Python 3.11 or later is required. The application reads configuration from process environment variables; it does not automatically parse a `.env` file. The defaults are suitable for a local development run without creating one.

### 2. Start the application

```bash
python main.py
```

Or run Uvicorn directly with reload enabled during development:

```bash
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). The liveness endpoint is `/api/health`; `/api/ready` checks database availability and the initialized schema. Interactive API documentation is available at `/docs` when `APP_ENV` is not `production`.

The default SQLite file is `data/frail.sqlite3`; its parent directory is created automatically and database files are ignored by Git. With `DEMO_SEED=true`, 16 synthetic transfers are inserted only when the database contains no transactions. Existing data is not overwritten.

To start with an empty dataset, set `DEMO_SEED=false` before the first launch.

**PowerShell configuration example**

```powershell
$env:APP_ENV = "development"
$env:DEMO_SEED = "true"
python main.py
```

**Linux / macOS configuration example**

```bash
export APP_ENV=development
export DEMO_SEED=true
python main.py
```

### 3. Run tests and lint

```bash
python -m pytest
python -m pip install "ruff>=0.17.8,<1.0"
ruff check .
```

The CI workflow runs Python 3.11, 3.12, and 3.13 tests against a PostgreSQL service, checks dashboard JavaScript syntax, executes Ruff, builds the Docker image, and smoke-tests production named-user bootstrap, sign-in, CSRF-protected transaction writes, rate limiting, and readiness.

## Configuration

Copy `.env.example` as a reference for local settings, but export the variables in your shell or configure them in your process manager. Never commit a real `.env` file or secret.

| Variable | Default | Purpose |
| --- | --- | --- |
| `APP_ENV` | `development` | Set to `production` to disable interactive API docs and require named-user authentication with PostgreSQL. |
| `DATABASE_PATH` | `data/frail.sqlite3` | SQLite database file path. Use persistent storage in a container. |
| `DEMO_SEED` | `true` | Seed synthetic records only into an empty database. Must be `false` in production. |
| `AUTH_ENABLED` | `false` | Enables named-user authentication; requires `DATABASE_URL`. Required in production. |
| `DATABASE_URL` | empty | PostgreSQL connection URL for users, sessions, investigations and case/auth audit events. |
| `SESSION_TTL_SECONDS` | `28800` | Named-user session lifetime, from 600 to 86400 seconds. |
| `API_KEY` | empty | Legacy shared API key for local/development compatibility. Not used in production named-user mode. |
| `CORS_ORIGINS` | local origins in development; empty in Compose | Exact trusted browser origins. Same-origin dashboard requests do not need CORS entries; wildcard origins are rejected in named-user mode. |
| `DB_PASSWORD` | unset | PostgreSQL password supplied to the Compose services. Generate a random hex value and keep it in a secret manager. |
| `HIGH_VALUE_THRESHOLD` | `25000` | Amount threshold for the high-value rule, interpreted in the transaction's currency units. |
| `RISK_ALERT_THRESHOLD` | `40` | Minimum score in the flagged queue; integer from 0 to 100. |
| `RATE_LIMIT_REQUESTS` | `120` | Maximum API requests from one client address in a fixed window. Applies within one app process. |
| `RATE_LIMIT_WINDOW_SECONDS` | `60` | Fixed-window duration in seconds; integer from 1 to 3600. |

In production, set `AUTH_ENABLED=true`, provide a PostgreSQL `DATABASE_URL`, and set `DEMO_SEED=false`. `API_KEY` remains only for the legacy local/development path. The named-user deployment creates no default administrator and has no public registration endpoint. Bootstrap the first administrator with `scripts/manage_user.py` as described in [Named users and PostgreSQL investigations](docs/IDENTITY_AND_RBAC.md).

When named-user authentication is enabled, the browser stores only an HttpOnly session cookie; mutating requests include the CSRF cookie value in `X-CSRF-Token`. Passwords are hashed with Argon2id. The default session lifetime is eight hours.

## Using the workspace

### Dashboard and transaction analysis

The overview presents aggregate counts and the risk distribution for the current dataset. The priority queue sorts records by risk score. Open **Transactions** to search and filter. Select **Inspect signals** on a row to view each applied rule, point contribution, and explanation. Use **Add transaction** to create a validated record; the service assigns its identifier and computes its score.

### Relationship network

A transaction becomes a directed sender-to-receiver edge. Account connectivity is based on observed links in the selected dataset. Select a node to inspect connected-account count, transaction count, observed volume, and linked risk. The graph is bounded in the browser to keep rendering responsive; the API limits one network request to 2,000 transactions.

Use **Find a shortest observed path** to trace directed sender-to-receiver relationships between two account identifiers. The API uses deterministic breadth-first search, supports a maximum depth of six hops, and returns one shortest path with transaction references, per-currency edge volumes, and maximum/average linked risk. Searches are bounded to the current 10,000-transaction analysis sample. A missing path means only that no path was found in this observed sample and depth bound; it is not evidence that no relationship exists outside the dataset.

### Investigations

Create a case with one or more existing transaction IDs separated by commas. The application validates the references. Case status can be moved through open, investigating, and closed. Select **Notes** to update the case narrative as the review progresses. Status and note changes are recorded as audit events.

### CSV export

Select **Export data** to download scored transaction rows and signal codes. Export access follows the same API-key requirement as analytical endpoints.

## API reference

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/health` | Health check; no API key required. |
| `GET` | `/api/settings` | Non-secret runtime metadata. |
| `GET` | `/api/summary` | Workspace metrics and currency-aware totals. |
| `GET` | `/api/transactions` | Searchable, filterable scored transactions. |
| `POST` | `/api/transactions` | Create one validated transaction. |
| `POST` | `/api/transactions/bulk` | Atomically insert 1–500 validated transactions. |
| `GET` | `/api/alerts` | Records at or above the configured alert threshold. |
| `GET` | `/api/network` | Account nodes, directed edges, and component metrics. |
| `GET` | `/api/network/path` | Shortest observed directed account path with edge-level evidence. |
| `GET` | `/api/analytics?days=30` | Trend series, risk drivers, PageRank, flow motifs, and concentration analytics. |
| `GET` | `/api/accounts/{account_id}` | Account dossier with inbound/outbound activity, counterparties, currency totals, and recent transactions. |
| `POST` | `/api/transactions/import.csv` | Atomic UTF-8 CSV import; 2 MB and 500-row limits. |
| `GET` | `/api/cases` | Investigation cases. |
| `POST` | `/api/cases` | Create a case from known transaction IDs. |
| `PATCH` | `/api/cases/{case_id}` | Update case status and/or notes. |
| `GET` | `/api/audit` | Recent write events with previous and event hashes. |
| `GET` | `/api/audit/verify` | Recompute the retained audit chain and report its first invalid event. |
| `GET` | `/api/cases/{case_id}/evidence.json` | Download a case evidence snapshot with direct and linked records plus SHA-256 digest. |
| `GET` | `/api/export.csv` | CSV export of scored transactions. |

Except for health and public settings, send the configured key using `X-API-Key`.

Example request:

```bash
curl -X POST http://127.0.0.1:8000/api/transactions \
  -H "Content-Type: application/json" \
  -H "X-API-Key: YOUR_LOCAL_API_KEY" \
  -d '{
    "sender_account": "ACC-1001",
    "receiver_account": "ACC-2001",
    "amount": 12500.0,
    "currency": "INR",
    "occurred_at": "2026-12-24T08:30:00+05:30",
    "channel": "UPI",
    "counterparty": "Synthetic counterparty"
  }'
```

Amounts must be positive, finite, and no greater than 100,000,000. Currency values must be three uppercase letters. Timestamps must include a timezone. Sender and receiver identifiers must differ. Unknown request fields are rejected. Bulk insertion is capped at 500 rows.

### CSV transaction ingestion

Open **Transactions** and choose **Import CSV**, or call the API directly. The CSV must be UTF-8 (a UTF-8 BOM is accepted), with unique column names. Required columns are `sender_account`, `receiver_account`, and `amount`; optional columns are `currency`, `occurred_at`, `channel`, and `counterparty`. The default currency is INR, the timestamp defaults to the current UTC time, and channel defaults to `transfer`. Imports are atomic: if any row is invalid, no rows are inserted and the response lists row-level field errors. The upload is limited to 2 MB and 500 transactions.

Example:

```csv
sender_account,receiver_account,amount,currency,occurred_at,channel
ACC-1001,ACC-2001,12500,INR,2026-12-24T08:30:00+05:30,UPI
ACC-2001,ACC-3001,11000,INR,2026-12-24T08:35:00+05:30,IMPS
```

### Case evidence packs

Open **Investigations** and select **Evidence pack** on a case, or request `GET /api/cases/{case_id}/evidence.json`. The snapshot includes the case record, its directly linked transactions, any related transactions referenced by pass-through signals, up to 100 account profiles, the network formed by included records, and relevant audit events from the retained audit window.

The manifest digest is SHA-256 over the canonical JSON encoding of the `evidence` object only. The manifest itself is excluded. After installing the project dependencies, run `python scripts/verify_evidence.py path/to/FRAIL-case-evidence.json`; exit status 0 means the digest matches, and a non-zero exit status means the pack is malformed or has changed. Recalculate it after download before relying on the file:

```python
import hashlib
import json
from pathlib import Path

pack = json.loads(Path("FRAIL-case-evidence.json").read_text(encoding="utf-8"))
canonical = json.dumps(
    pack["evidence"],
    sort_keys=True,
    separators=(",", ":"),
    ensure_ascii=False,
    default=str,
)
actual = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
assert actual == pack["manifest"]["digest"]
```

The digest proves only that the evidence object still matches the supplied digest. The evidence file is not digitally signed, and the manifest states `externally_signed=false`. Preserve the downloaded file and digest through a separately controlled evidence-handling process.

### Audit hash chain

Each new audit event records the previous event hash and a SHA-256 digest over its canonical event fields. Existing audit rows are chained during database initialization if they have no chain hashes. Use **Verify chain** in the Audit page or `GET /api/audit/verify` to recompute the retained sequence. The API reports the number of events checked, the first invalid event (if any), the terminal hash, and `externally_anchored=false`.

This is tamper-evident within the retained SQLite sequence, not immutable storage. A person with write access to the database can rewrite the entire chain or truncate its tail. For evidentiary or regulated use, periodically anchor the terminal hash in an independent append-only system or trusted timestamping/signing service, and retain exported evidence separately. Do not describe the built-in chain as a digital signature or non-repudiation mechanism.

## Risk model and interpretation

The engine evaluates available history in chronological order. Every triggered rule adds points, with a maximum score of 100. Multiple signals may apply to a transaction.

| Signal | Points | Rule |
| --- | ---: | --- |
| High-value transfer | 30 | Amount is at or above `HIGH_VALUE_THRESHOLD` in the transaction's own currency units. |
| Unusual transfer velocity | 20 | Sender has initiated at least four transfers in a rolling one-hour window. |
| New account relationship | 15 | No earlier observed transfer exists for the sender/receiver pair. |
| Round-amount transfer | 10 | Amount is at least 1,000 and an exact multiple of 1,000. |
| Potential circular flow | 25 | Earlier directed edges form a path of up to four steps from receiver back to sender. |
| High-connectivity recipient | 10 | Recipient has earlier inbound links from at least four distinct senders. |
| Rapid multi-recipient activity | 15 | Sender has paid at least four distinct recipients in a rolling one-hour window. |
| Rapid multi-sender aggregation | 15 | Recipient has received from at least four distinct senders in a rolling one-hour window. |
| Rapid inbound-to-outbound movement | 20 | A same-currency inbound transfer of at least 80% of the outgoing amount arrived within the previous 30 minutes; the earlier transaction IDs are linked in the signal. |
| Sender-baseline amount outlier | 15 | Amount has a robust median/MAD deviation of at least 4.0 after at least five prior same-currency transfers from that sender. |

Risk bands are `low` (0–39), `medium` (40–69), and `high` (70–100). The configurable alert threshold is separate from the risk band. A new counterparty or round amount is not inherently suspicious; analysts must consider context, source-data quality, and false positives. These rules are not trained or validated predictive models and have no claimed precision, recall, or ROC-AUC.

Amounts are not converted using FX rates. If multiple currencies are present, monetary totals are shown per currency; unlike currencies are never added together. The high-value threshold is interpreted in the currency units of each record, so deployments using multiple currencies should set rule thresholds carefully or extend the engine with an explicit FX policy.

### Advanced analytics methodology

The advanced workspace offers daily UTC trends, counts and point contributions by risk rule, sender-count HHI, separate per-currency sender-volume HHI, and weighted directed PageRank (damping 0.85, 35 iterations). The HHI is a descriptive 0–10,000 concentration index, not a legal or compliance cutoff. Account dossiers show inbound and outbound volumes by currency, linked counterparties, signal frequencies, and recent records. PageRank measures structural position in the observed directed network; it is not an account-level fraud probability.

The sender outlier rule uses the median and median absolute deviation (MAD), with a 5% median scale floor and a minimum of five prior observations. Temporal fan-in/fan-out and pass-through patterns are short-window indicators. These calculations are deterministic descriptive rules, not trained models; no predictive accuracy is claimed.

## Architecture

```text
Browser dashboard
  ├── static HTML / CSS / JavaScript
  └── same-origin JSON requests
          |
          v
FastAPI application
  ├── Pydantic validation and API-key guard
  ├── transaction / case / audit endpoints
  ├── deterministic temporal and amount-baseline analysis
  ├── PageRank, concentration, trend, and account intelligence
  └── deterministic analysis engine
          |
          v
SQLite database
  ├── transactions
  ├── cases
  └── audit_log
```

Further detail: [Architecture](docs/ARCHITECTURE.md) and [Threat model](docs/THREAT_MODEL.md).

## Container deployment

The Docker image runs as a non-root user. Compose runs PostgreSQL alongside FRAIL, drops Linux capabilities, enables a read-only root filesystem for the app, persists SQLite and PostgreSQL data in named volumes, and gates readiness on an active administrator. Production uses named-user authentication and does not use the legacy shared API key.
On a reviewed push to main, CI is configured to publish a versioned image to GHCR after all validation jobs pass. Pull requests do not publish images. See [Published container image](docs/DEPLOYMENT.md#published-container-image) for the expected versioned image reference; confirm the package exists and its visibility before pulling.

**Linux / macOS**

```bash
export DB_PASSWORD="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export DEMO_SEED=false
docker compose up -d postgres
docker compose run --build --rm --no-deps frail python scripts/manage_user.py create-admin --username frail-admin --display-name "FRAIL Administrator"
docker compose run --rm --no-deps frail python scripts/migrate_legacy_cases.py
docker compose up --build -d frail
docker compose ps
```

**Windows PowerShell**

```powershell
$env:DB_PASSWORD = (python -c "import secrets; print(secrets.token_hex(32))")
$env:DEMO_SEED = "false"
docker compose up -d postgres
docker compose run --build --rm --no-deps frail python scripts/manage_user.py create-admin --username frail-admin --display-name "FRAIL Administrator"
docker compose run --rm --no-deps frail python scripts/migrate_legacy_cases.py
docker compose up --build -d frail
docker compose ps
```

The first administrator password is prompted securely by the CLI. Keep `DB_PASSWORD` in a deployment secret manager; do not write it into source control.
The host port defaults to `127.0.0.1:8000` so it is not directly exposed to the network. User accounts are created by an administrator; there is no public self-registration. Change the port with `PORT`. Set `BIND_ADDRESS` only when a separate ingress container needs to reach the service; secure that network with firewall rules. Optional `HIGH_VALUE_THRESHOLD`, `RISK_ALERT_THRESHOLD`, and `CORS_ORIGINS` variables are forwarded to the container. The production Compose profile requires `DEMO_SEED=false`; synthetic demo records are available only in the local development profile. Existing databases are not reseeded.

Use `docker compose logs -f frail` to inspect logs. Use `docker compose down` to stop the app and database without deleting the `frail-data` or `frail-postgres-data` volumes. Do not run `docker compose down -v` unless deleting that database is intentional. Back up the volume before upgrades.

For an internet-facing deployment, place the app behind a TLS-terminating reverse proxy or managed ingress, restrict inbound access, apply an ingress request-body limit and shared rate limits, use a secret manager for database credentials, and set a deliberate origin policy. The app still stores transactions in SQLite in this release, so it remains a single-host application even though user and case records are PostgreSQL-backed. See [Deployment and recovery](docs/DEPLOYMENT.md) and [Named users and PostgreSQL investigations](docs/IDENTITY_AND_RBAC.md). No hosting provider or paid resource is provisioned by this repository.

## Database backup and recovery

FRAIL provides an online SQLite backup command that uses SQLite's backup API, so it includes committed WAL-mode data without copying a live database file by hand. Backup files are created with owner-only permissions where supported. Backups are written under the ignored `data/backups/` directory by default.

**Create and verify a backup**

```bash
python scripts/backup_database.py
python scripts/verify_database.py data/backups/frail-YYYYMMDDTHHMMSSZ.sqlite3
```

For Docker Compose, write backups into the persistent `frail-data` volume:

```bash
docker compose exec frail python scripts/backup_database.py
docker compose exec frail python scripts/verify_database.py /app/data/backups/NAME.sqlite3
```

**Restore a backup**

Stop every FRAIL process before replacing a database. The restore utility checks SQLite integrity, schema compatibility, and the retained audit chain, stages and verifies a replacement, creates a pre-restore safety backup, and then performs an atomic file replacement.

```bash
python scripts/restore_database.py --source data/backups/NAME.sqlite3 --target data/frail.sqlite3 --replace --confirm RESTORE
```

For Compose, after copying the backup into the named volume and stopping the service:

```bash
docker compose stop frail
docker compose run --rm --no-deps frail python scripts/restore_database.py --source /app/data/backups/NAME.sqlite3 --target /app/data/frail.sqlite3 --replace --confirm RESTORE
docker compose up -d
```

A restore to a new target does not require `--replace`. The `--allow-invalid-audit` flag is reserved for forensic recovery of a physically valid database whose audit chain is already invalid; it does not repair or certify that chain. Keep off-host copies of backups, restrict their file permissions, and periodically test restoration. A backup stored only in the same Docker volume does not protect against loss of that volume or host.

## Troubleshooting

- **Production reports no administrator/readiness failure:** start PostgreSQL, bootstrap the first administrator with `scripts/manage_user.py create-admin`, and then start FRAIL.
- **Dashboard returns 401:** sign in using an active named user. In local legacy mode, configure the shared `API_KEY` and select **Apply**.
- **Demo workspace is empty:** set `DEMO_SEED=true` before the first launch against an empty database.
- **SQLite cannot write:** verify write access to the configured database parent directory or container volume. Do not share one SQLite file across multiple hosts.
- **CORS blocks a separate web origin:** add the exact origin to `CORS_ORIGINS`; avoid wildcards.
- **Mixed-currency totals appear separately:** this is intentional. FRAIL does not infer foreign-exchange rates.
- **Large request rejected:** reduce payload size or batches. Apply an ingress limit as well because the application rejects declared content lengths above 2 MB.
- **No Docker runtime is available:** use the Python quick-start path with Uvicorn.

## Scope and limitations

FRAIL is a single-host analyst-support application. It does not connect to banks, payment rails, sanctions screening, KYC systems, credit bureaus, or external graph stores. It has no MFA, enterprise SSO, tenant isolation, distributed rate limiter, externally anchored audit hashes, immutable audit storage, data-retention scheduler, FX conversion, model monitoring, or regulatory certification. Named-user sessions and RBAC are now implemented, but transaction facts and analysis remain SQLite-backed, so the application is not horizontally scalable in this release.

Do not use FRAIL as an automated decision system or as the sole basis for freezing accounts, denying services, filing reports, or making law-enforcement referrals. Complete a formal security, privacy, model-governance, operational-resilience, and compliance review before any real financial data or production investigation workflow is considered.

## Repository guide

- [PLAN.md](PLAN.md) — definition of done and milestones.
- [PROGRESS.md](PROGRESS.md) — delivery status, decisions, and remaining limitations.
- [CHANGELOG.md](CHANGELOG.md) — change history.
- [SECURITY.md](SECURITY.md) — vulnerability reporting and security posture.
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — components and data flow.
- [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md) — assets, trust boundaries, and residual risks.
- [docs/IDENTITY_AND_RBAC.md](docs/IDENTITY_AND_RBAC.md) — named-user authentication, role permissions, PostgreSQL cases, and migration.
