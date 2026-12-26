# Architecture

## Components

1. **Browser UI** — static HTML, CSS, and JavaScript served by FastAPI. API calls are same-origin. User-controlled values inserted into HTML are escaped, while graph labels are rendered as SVG text nodes.
2. **HTTP layer** — an outer ASGI middleware buffers and caps actual request bytes at 2 MB before routing, checks Content-Length, rejects invalid request framing, and applies browser security headers to normal and rejected responses. FastAPI routes validate payloads with Pydantic, enforce API-key checks when configured, and bound list sizes. A process-local fixed-window limiter applies per-client request budgets to API paths, with health/readiness exemptions and explicit 429 responses.
3. **Analysis engine** — deterministic transaction rules run in chronological order. Each signal contains a code, label, point contribution, and explanation; the score is capped at 100.
4. **Network and behavioural intelligence** — directed account edges feed weighted PageRank; short-window fan-in/fan-out and pass-through rules use chronologically ordered evidence; median/MAD baselines identify unusual sender amounts. Descriptive analytics calculate UTC daily trends and concentration indices, keeping currencies separate.
5. **Network aggregation** — directed account edges are aggregated from the selected transaction history. An undirected projection is used only for connection counts and connected-component analysis.
6. **Persistence** — SQLite stores transaction facts, case records, and audit events. Statements use bound parameters; indexes cover common time and account access paths. The application records a schema version in `PRAGMA user_version`, exposes a database readiness check, and provides online backup, verification, and guarded restore utilities.

## Data flow

```text
Analyst browser
  -> FastAPI request validation
  -> API-key check (when enabled)
  -> SQLite read/write
  -> chronological risk analysis
  -> network and summary aggregation
  -> JSON / CSV response
```

The liveness endpoint checks application process/database reachability; the readiness endpoint verifies core tables and the supported schema version. Production configuration requires a strong API key and disables synthetic demo seeding.

Risk is computed at read time rather than stored as a field that could become stale when new history is ingested. A case evidence snapshot collects direct case transactions, signal-referenced related records, bounded account context, a graph of included records, and relevant retained audit events. Transaction and case writes create an audit event in the same SQLite transaction as the corresponding record.

## Storage model

- `transactions`: transaction attributes supplied by an analyst, generated UUID, UTC timestamp, and bounded metadata.
- `cases`: title, status, analyst risk rating, linked transaction identifiers, notes, and timestamps.
- `audit_log`: actor label, action, entity reference, compact event detail, timestamp, previous hash, and event hash.

Every new event hashes canonical event fields plus the previous event hash using SHA-256. Existing rows from the earlier schema are chained in row order during initialization when no hashes are present. `/api/audit/verify` recalculates the retained chain. Case evidence packs are canonical JSON snapshots; their manifest stores the SHA-256 digest of the `evidence` object (not the manifest).

CSV ingestion validates all rows before a single bulk database transaction. Import-generated transaction events are attributed to `csv-import`. A rejected file creates no partial transaction writes.

SQLite schema creation is idempotent, adds missing audit hash columns to legacy databases, backfills an unchained legacy audit sequence, records schema version 1 in `PRAGMA user_version`, and refuses to open a database marked with a newer schema version. This is a small-app migration baseline, not a general migration framework. Operators should use the online backup and verification commands before replacing the application.

## Risk engine

Rules are deterministic and readable. Velocity uses a rolling one-hour window per sender. New relationships are compared with earlier records. Circular-flow detection searches the previously observed directed graph up to four edges. Recipient connectivity counts distinct earlier senders.

Rule details are returned with each transaction as signal code, label, points, and explanation. The transaction explorer presents this information to the analyst. Investigation status and notes are updated independently.

Currency totals are grouped by three-letter currency code. Thresholds are interpreted in each record's own units; no foreign-exchange conversion is performed.

## Scaling boundaries

The API limits bulk insertion to 500 records, transaction list results to 1,000, the in-memory analysis sample to 10,000, and individual network requests to 2,000 records. Dashboard graph rendering is bounded to 55 nodes in its full view and 13 in its compact preview. Directed path exploration uses breadth-first search over the bounded 10,000-transaction sample, returns one deterministic shortest path, and caps the hop depth at six. Full-history rule evaluation is appropriate only for small demonstration datasets. PageRank is iterative and deterministic; concentration statistics are descriptive only. Evidence packs cap account profiles at 100, counterparty details at 10 per profile, and audit event selection at the latest 500 stored events. The evidence digest is unsigned and the audit chain is not externally anchored. The CSV parser accepts a strict 2 MB / 500-row envelope. A scaled system would need incremental feature computation, async processing, a graph store or indexed edge service, database migrations, and monitored performance budgets.
