# Changelog

## 1.0.0 - 2026-12-24

### Added

- FastAPI service and responsive financial-intelligence dashboard.
- SQLite persistence for transactions, investigation cases, and audit events.
- Explainable deterministic risk scoring for high-value transfers, velocity, new relationships, round amounts, circular paths, and recipient connectivity.
- Directed account relationship graph and connected-component metrics.
- Transaction filtering, signal-level explanation view, bulk JSON ingestion, and CSV export.
- Case creation, status lifecycle, editable analyst notes, and audit events.
- API-key access checks, production fail-closed configuration, Pydantic validation, request-size guard, and security headers.
- GitHub Actions matrix testing and Ruff linting.
- Docker image and hardened Docker Compose deployment configuration.
- Project plan, progress record, architecture guide, threat model, and security policy.

### Notes

- All bundled demonstration transactions use synthetic account identifiers and values.
- Risk scores are analyst-prioritisation heuristics, not findings of fraud or validated model predictions.
- No external hosting provider or paid production resource is provisioned.
- SQLite persistence requires operator-managed backups and is intended for a small demonstration workload.
