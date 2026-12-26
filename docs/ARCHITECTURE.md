# Architecture

## Components

1. **Browser UI** — static HTML, CSS, and JavaScript served by FastAPI. API calls are same-origin. User-controlled values inserted into HTML are escaped, while graph labels are rendered as SVG text nodes.
2. **HTTP layer** — an outer ASGI middleware buffers and caps actual request bytes at 2 MB before routing, checks Content-Length, rejects invalid request framing, and applies browser security headers to normal and rejected responses. FastAPI routes validate payloads with Pydantic, enforce named-user sessions and role permissions in production, retain shared API-key compatibility only for local/development mode, and bound list sizes. Unsafe browser requests require a session-backed CSRF token. A process-local fixed-window limiter applies per-client request budgets to API paths, with health/readiness exemptions and explicit 429 responses.
3. **Analysis engine** — deterministic transaction rules run in chronological order. Each signal contains a code, label, point contribution, and explanation; the score is capped at 100.
4. **Network and behavioural intelligence** — directed account edges feed weighted PageRank; short-window fan-in/fan-out and pass-through rules use chronologically ordered evidence; median/MAD baselines identify unusual sender amounts. Descriptive analytics calculate UTC daily trends and concentration indices, keeping currencies separate.
5. **Network aggregation** — directed account edges are aggregated from the selected transaction history. An undirected projection is used only for connection counts and connected-component analysis.
6. **Transaction persistence and analysis** — SQLite stores transaction facts and transaction audit events in this release. Statements use bound parameters; indexes cover time and account lookups. SQLite schema versioning, readiness, online backup, verification and guarded restore apply to this store.
7. **Identity and investigation persistence** — PostgreSQL stores named users, Argon2 password hashes, hashed session/CSRF tokens, investigation cases, creator/updater identity, and a separate SHA-256-linked audit chain for authentication, user administration and case changes. Schema is installed by the SQL migration in the migrations directory.

## Data flow

```text
Analyst browser
  -> named-user login / PostgreSQL-backed session
  -> CSRF and role permission checks
  -> SQLite transaction facts and analysis
  -> PostgreSQL users, sessions, investigation cases and case audit
  -> JSON / CSV response
```

The liveness endpoint checks application and SQLite reachability; readiness verifies the SQLite schema and, when named-user mode is enabled, PostgreSQL schema plus at least one active administrator. Production requires named-user mode, PostgreSQL and disabled demo seeding.

Risk is computed at read time rather than stored as a field that could become stale when new history is ingested. A case evidence snapshot collects direct case transactions, signal-referenced related records, bounded account context, a graph of included records, and relevant retained audit events. Transaction writes create an SQLite audit event in the same SQLite transaction. User, session and investigation writes create PostgreSQL audit events in the same PostgreSQL transaction. The audit API combines events from both stores; integrity verification reports each chain independently.

## Storage model

- SQLite `transactions`: transaction attributes supplied by an analyst, generated UUID, UTC timestamp, and bounded metadata.
- SQLite `audit_log`: transaction actor username, action, entity reference, compact event detail, timestamp, previous hash, and event hash.
- PostgreSQL `frail_users` / `frail_sessions`: named identities, Argon2 hashes, roles, active/lock state, hashed session and CSRF values, expiry and revocation.
- PostgreSQL `frail_cases`: title, status, analyst risk rating, linked transaction IDs as JSONB, notes, creator/updater identity, revision, and timestamps.
- PostgreSQL `frail_audit_events` / `frail_audit_head`: authentication, user-administration and investigation audit events in a second SHA-256 chain.

Every new event hashes canonical event fields plus the previous event hash using SHA-256. Existing rows from the earlier schema are chained in row order during initialization when no hashes are present. `/api/audit/verify` recalculates the retained chain. Case evidence packs are canonical JSON snapshots; their manifest stores the SHA-256 digest of the `evidence` object (not the manifest).

CSV ingestion validates all rows before a single bulk database transaction. Import-generated transaction events are attributed to the signed-in username. The legacy-case migration command copies existing SQLite cases to PostgreSQL after an administrator is bootstrapped; case IDs and transaction links remain unchanged, and the administrator is recorded as the migration owner. A rejected file creates no partial transaction writes.

SQLite schema creation is idempotent, adds missing audit hash columns to legacy databases, backfills an unchained legacy audit sequence, records schema version 1 in `PRAGMA user_version`, and refuses to open a database marked with a newer schema version. This is a small-app migration baseline, not a general migration framework. Operators should use the online backup and verification commands before replacing the application.

## Risk engine

Rules are deterministic and readable. Velocity uses a rolling one-hour window per sender. New relationships are compared with earlier records. Circular-flow detection searches the previously observed directed graph up to four edges. Recipient connectivity counts distinct earlier senders.

Rule details are returned with each transaction as signal code, label, points, and explanation. The transaction explorer presents this information to the analyst. Investigation status and notes are updated independently.

Currency totals are grouped by three-letter currency code. Thresholds are interpreted in each record's own units; no foreign-exchange conversion is performed.

## Scaling boundaries

The API limits bulk insertion to 500 records, transaction list results to 1,000, the in-memory analysis sample to 10,000, and individual network requests to 2,000 records. Dashboard graph rendering is bounded to 55 nodes in its full view and 13 in its compact preview. Directed path exploration uses breadth-first search over the bounded 10,000-transaction sample, returns one deterministic shortest path, and caps the hop depth at six. Full-history rule evaluation is appropriate only for small demonstration datasets. PageRank is iterative and deterministic; concentration statistics are descriptive only. Evidence packs cap account profiles at 100, counterparty details at 10 per profile, and audit event selection at the latest 500 stored events. The evidence digest is unsigned and the audit chain is not externally anchored. The CSV parser accepts a strict 2 MB / 500-row envelope. A scaled multi-host system would also need transaction persistence moved from SQLite to a shared database, incremental feature computation, async processing, a graph store or indexed edge service, database migrations, and monitored performance budgets. PostgreSQL-backed users/cases alone do not make this release horizontally scalable.
