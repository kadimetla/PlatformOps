CREATE TABLE IF NOT EXISTS memory_schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS memory_turns (
    turn_id BIGSERIAL PRIMARY KEY,
    org_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    thread_id TEXT NOT NULL,
    role TEXT NOT NULL,
    body TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT memory_turns_role CHECK (role IN ('user', 'assistant')),
    CONSTRAINT memory_turns_org_not_blank CHECK (btrim(org_id, E' \t\r\n') <> ''),
    CONSTRAINT memory_turns_user_not_blank CHECK (btrim(user_id, E' \t\r\n') <> ''),
    CONSTRAINT memory_turns_thread_not_blank CHECK (btrim(thread_id, E' \t\r\n') <> '')
);

CREATE INDEX IF NOT EXISTS memory_turns_scope_idx
    ON memory_turns (org_id, user_id, thread_id, turn_id);
