# Architecture

## Components

1. **Browser UI** — static HTML, CSS, and JavaScript served by FastAPI. API calls are same-origin. User-controlled values inserted into HTML are escaped, while graph labels are rendered as SVG text nodes.
2. **HTTP layer** — FastAPI routes validate payloads with Pydantic, enforce API-key checks when configured, bound list sizes, and set browser security headers.
3. **Analysis engine** — deterministic transaction rules run in chronological order. Each signal contains a code, label, point contribution, and explanation; the score is capped at 100.
4. **Network aggregation** — directed account edges are aggregated from the selected transaction history. An undirected projection is used only for connection counts and connected-component analysis.
5. **Persistence** — SQLite stores transaction facts, case records, and audit events. Statements use bound parameters; indexes cover common time and account access paths.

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

Risk is computed at read time rather than stored as a field that could become stale when new history is ingested. Transaction and case writes create an audit event in the same SQLite transaction as the corresponding record.

## Storage model

- `transactions`: transaction attributes supplied by an analyst, generated UUID, UTC timestamp, and bounded metadata.
- `cases`: title, status, analyst risk rating, linked transaction identifiers, notes, and timestamps.
- `audit_log`: actor label, action, entity reference, compact event detail, and timestamp.

SQLite schema creation is idempotent. This release does not include a versioned schema migration framework. Operators must back up the database before replacing the application.

## Risk engine

Rules are deterministic and readable. Velocity uses a rolling one-hour window per sender. New relationships are compared with earlier records. Circular-flow detection searches the previously observed directed graph up to four edges. Recipient connectivity counts distinct earlier senders.

Rule details are returned with each transaction as signal code, label, points, and explanation. The transaction explorer presents this information to the analyst. Investigation status and notes are updated independently.

Currency totals are grouped by three-letter currency code. Thresholds are interpreted in each record's own units; no foreign-exchange conversion is performed.

## Scaling boundaries

The API limits bulk insertion to 500 records, transaction list results to 1,000, the in-memory analysis sample to 10,000, and individual network requests to 2,000 records. Dashboard graph rendering is bounded to 55 nodes in its full view and 13 in its compact preview. Full-history rule evaluation is appropriate only for small demonstration datasets. A scaled system would need incremental feature computation, async processing, a graph store or indexed edge service, database migrations, and monitored performance budgets.
