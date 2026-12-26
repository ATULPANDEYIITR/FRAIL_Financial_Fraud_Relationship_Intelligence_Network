-- FRAIL PostgreSQL identity, session, investigation, and audit schema.
-- Apply with PostgresStore.initialize. Every statement is safe to run more than once.

CREATE TABLE IF NOT EXISTS frail_schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS frail_users (
    id UUID PRIMARY KEY,
    username VARCHAR(64) NOT NULL UNIQUE,
    display_name VARCHAR(120) NOT NULL,
    password_hash TEXT NOT NULL,
    role VARCHAR(24) NOT NULL CHECK (role IN ('admin', 'investigator', 'analyst', 'viewer')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    failed_login_attempts INTEGER NOT NULL DEFAULT 0 CHECK (failed_login_attempts >= 0),
    locked_until TIMESTAMPTZ,
    last_login_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_frail_users_role_active
    ON frail_users(role, is_active);

CREATE TABLE IF NOT EXISTS frail_sessions (
    id UUID PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES frail_users(id) ON DELETE CASCADE,
    token_hash CHAR(64) NOT NULL UNIQUE,
    csrf_hash CHAR(64) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ,
    ip_address VARCHAR(64),
    user_agent VARCHAR(512),
    CHECK (expires_at > created_at)
);

CREATE INDEX IF NOT EXISTS idx_frail_sessions_user_active
    ON frail_sessions(user_id, expires_at DESC)
    WHERE revoked_at IS NULL;

CREATE TABLE IF NOT EXISTS frail_cases (
    id VARCHAR(36) PRIMARY KEY,
    title VARCHAR(160) NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'investigating', 'closed')),
    risk_score INTEGER NOT NULL CHECK (risk_score BETWEEN 0 AND 100),
    transaction_ids JSONB NOT NULL DEFAULT '[]'::jsonb
        CHECK (jsonb_typeof(transaction_ids) = 'array'),
    notes VARCHAR(2000) NOT NULL DEFAULT '',
    created_by UUID NOT NULL REFERENCES frail_users(id) ON DELETE RESTRICT,
    updated_by UUID NOT NULL REFERENCES frail_users(id) ON DELETE RESTRICT,
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_frail_cases_status_updated
    ON frail_cases(status, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_frail_cases_created_by_updated
    ON frail_cases(created_by, updated_at DESC);

CREATE TABLE IF NOT EXISTS frail_audit_events (
    sequence_id BIGSERIAL PRIMARY KEY,
    event_id UUID NOT NULL UNIQUE,
    actor_id UUID REFERENCES frail_users(id) ON DELETE RESTRICT,
    actor_username VARCHAR(64) NOT NULL,
    action VARCHAR(80) NOT NULL,
    entity_type VARCHAR(40) NOT NULL,
    entity_id VARCHAR(128) NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    previous_hash CHAR(64) NOT NULL,
    event_hash CHAR(64) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_frail_audit_occurred
    ON frail_audit_events(occurred_at DESC, sequence_id DESC);

CREATE TABLE IF NOT EXISTS frail_audit_head (
    singleton BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (singleton),
    terminal_hash CHAR(64) NOT NULL
);

INSERT INTO frail_audit_head(singleton, terminal_hash)
VALUES (TRUE, repeat('0', 64))
ON CONFLICT (singleton) DO NOTHING;

INSERT INTO frail_schema_migrations(version)
VALUES (1)
ON CONFLICT (version) DO NOTHING;
