# Named users, role permissions, and PostgreSQL investigations

## Scope

FRAIL v1.7 adds named-user authentication and PostgreSQL-backed investigation cases. It deliberately keeps the existing transaction facts, risk analysis, network analysis, and transaction audit events in the current SQLite store.

PostgreSQL stores:

- Named user accounts, role, active/lock state, Argon2id password hash, login timestamps.
- Opaque browser sessions and CSRF token hashes, expiry and revocation.
- Investigation case records, creator/updater identity, JSONB transaction links, revision and timestamps.
- Authentication, user-administration, and investigation audit events with a separate SHA-256 chain.

The application remains a single-host deployment because transaction storage and analysis still depend on SQLite. PostgreSQL-backed identity and cases do not, by themselves, make the complete application safe to horizontally scale.

## Roles and permissions

| Capability | Admin | Investigator | Analyst | Viewer |
| --- | --- | --- | --- | --- |
| Read overview, transactions, accounts and network | Yes | Yes | Yes | Yes |
| Create transactions and import CSV | Yes | Yes | Yes | No |
| Export transactions | Yes | Yes | Yes | Yes |
| Read and create investigations | Yes | Yes | Yes | Read |
| Update case notes | Any case | Any case | Own cases only | No |
| Change case status | Yes | Yes | No | No |
| Download case evidence | Yes | Yes | Yes | Yes |
| Read/verify audit trails | Yes | Yes | No | No |
| Create users / change roles / disable users | Yes | No | No | No |

Server-side checks are authoritative; hiding a dashboard button is only a usability control. The last active administrator cannot be demoted or deactivated. An administrator cannot deactivate or demote their own account through the user-management API. Disabling a user or changing their role revokes their active sessions.

## Authentication controls

- Passwords are hashed with Argon2id; plaintext passwords are never stored.
- Passwords must be at least 12 characters (maximum 128).
- There is no public registration endpoint. Only an administrator or the controlled bootstrap CLI creates accounts.
- Five failed password attempts trigger a 15-minute account lock.
- Session tokens and CSRF tokens are cryptographically random. Only SHA-256 digests are stored in PostgreSQL.
- Session cookies are HttpOnly, SameSite=Strict, Secure in production, and default to an eight-hour lifetime.
- Logout revokes the server-side session. Password change revokes other sessions while retaining the active session. Role changes and account deactivation revoke the user's sessions.
- Mutating browser requests require a CSRF token that matches the readable CSRF cookie and the session-backed hash.
- The application checks the session and role on each protected request; permissions are not trusted from browser state.

This release does not implement MFA, enterprise SSO, self-service password reset, email verification, or SCIM provisioning. Arrange a separate administrative recovery process for a lost administrator password; do not edit password hashes manually in PostgreSQL.

## First administrator bootstrap

The Docker Compose production profile starts PostgreSQL and the FRAIL service with named-user mode enabled. It does not create a default administrator. Bootstrap one explicitly.

**Linux / macOS**

```bash
export DB_PASSWORD="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export DEMO_SEED=false

docker compose up -d postgres

docker compose run --build --rm --no-deps frail \
  python scripts/manage_user.py create-admin \
  --username frail-admin \
  --display-name "FRAIL Administrator"

docker compose run --rm --no-deps frail python scripts/migrate_legacy_cases.py

docker compose up --build -d frail
docker compose ps
```

**Windows PowerShell**

```powershell
$env:DB_PASSWORD = (python -c "import secrets; print(secrets.token_hex(32))")
$env:DEMO_SEED = "false"

docker compose up -d postgres

docker compose run --build --rm --no-deps frail `
  python scripts/manage_user.py create-admin `
  --username frail-admin `
  --display-name "FRAIL Administrator"

docker compose run --rm --no-deps frail python scripts/migrate_legacy_cases.py

docker compose up --build -d frail
docker compose ps
```

The first administrator password is prompted securely by the CLI. Keep DB_PASSWORD in a protected deployment secret store; do not write it into source control, PowerShell profiles, or Git. The .env.example file contains placeholders only.

The bootstrap command is intentionally one-time: it refuses to create a second active administrator. Once signed in, use User administration to create accounts and assign roles. The CLI also supports:

```bash
python scripts/manage_user.py create-user \
  --username investigator-01 \
  --display-name "Investigator One" \
  --role investigator
```

The CLI reads the password interactively. To list users without exposing password hashes:

```bash
python scripts/manage_user.py list-users
```

## Migrate existing SQLite cases

FRAIL v1.6 stored investigation cases in SQLite. After PostgreSQL is initialized and an active administrator exists, run:

```bash
python scripts/migrate_legacy_cases.py
```

The migration is idempotent. It preserves each case ID, title, status, risk score, linked transaction IDs, notes, and timestamps. It attributes migrated cases to the first active PostgreSQL administrator and records a case.migrated audit event. It does not delete or modify the original SQLite case rows. The original SQLite transaction records stay in place and continue to be referenced by the migrated transaction IDs.

Do not run this migration before creating the first administrator: PostgreSQL intentionally requires an attributable active admin for migrated cases.

## Audit and evidence boundaries

The /api/audit endpoint combines recent PostgreSQL user/session/case events with SQLite transaction events, ordered by timestamp. /api/audit/verify reports integrity for each chain separately and combines their validity result. The chains are not cross-linked and are not externally anchored.

Investigation evidence packs combine the PostgreSQL case record with its linked SQLite transaction evidence and relevant audit events from both stores. The evidence digest is unsigned. Preserve the evidence file and digest separately if it is used in a controlled workflow.

## Backup and recovery

Back up both stores. A PostgreSQL backup alone does not contain SQLite transactions; a SQLite backup alone does not contain users, sessions, PostgreSQL cases, or case/auth audit events.

Stop application writes before creating a coordinated pair of backups:

```bash
mkdir -p backups
docker compose stop frail
docker compose exec -T postgres pg_dump -U frail -d frail -Fc > backups/frail-postgres.dump
docker compose run --rm --no-deps frail python scripts/backup_database.py
docker compose up -d frail
```

Verify the SQLite backup with the script and preserve its SHA-256 digest. Copy both backup sets to a separate, access-controlled, encrypted off-host destination. For recovery, stop FRAIL, restore both stores to a coordinated recovery point, verify both, and only then start FRAIL.

PostgreSQL restore example (use only after preserving the current database and stopping the app):

```bash
docker compose stop frail
cat backups/frail-postgres.dump | docker compose exec -T postgres pg_restore -U frail -d frail --clean --if-exists
docker compose up -d frail
```

Test restoration in a separate environment before relying on this procedure. pg_restore --clean is destructive to the target database.

## API reference

- POST /api/auth/login — sign in and set session/CSRF cookies.
- GET /api/auth/me — return the authenticated user's identity, role and permission list.
- POST /api/auth/logout — revoke the active session.
- POST /api/auth/change-password — change the current password and revoke other sessions.
- GET /api/admin/users, POST /api/admin/users, PATCH /api/admin/users/{id} — administrator-only user management.
- GET /api/cases, POST /api/cases, PATCH /api/cases/{id}, GET /api/cases/{id}/evidence.json — PostgreSQL-backed investigation workflows in named-user mode.

## Remaining production requirements

Named users and role checks are foundational controls, not a complete financial-services security programme. Before real financial data is introduced, complete independent application and infrastructure security testing; determine MFA/SSO requirements; implement a shared gateway rate limiter; establish encryption at rest and managed key rotation; implement retention/deletion and incident-response processes; and obtain the appropriate privacy, legal, and data-governance approvals.
