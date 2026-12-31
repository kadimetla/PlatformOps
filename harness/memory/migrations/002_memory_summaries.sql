CREATE TABLE IF NOT EXISTS memory_summaries (
    summary_id BIGSERIAL PRIMARY KEY,
    org_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    thread_id TEXT NOT NULL,
    body TEXT NOT NULL,
    turn_ids BIGINT[] NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT memory_summaries_body_not_blank CHECK (btrim(body, E' \t\r\n') <> ''),
    CONSTRAINT memory_summaries_has_sources CHECK (cardinality(turn_ids) > 0),
    CONSTRAINT memory_summaries_org_not_blank CHECK (btrim(org_id, E' \t\r\n') <> ''),
    CONSTRAINT memory_summaries_user_not_blank CHECK (btrim(user_id, E' \t\r\n') <> ''),
    CONSTRAINT memory_summaries_thread_not_blank CHECK (btrim(thread_id, E' \t\r\n') <> '')
);

CREATE INDEX IF NOT EXISTS memory_summaries_scope_idx
    ON memory_summaries (org_id, user_id, thread_id, summary_id);
