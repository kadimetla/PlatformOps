CREATE TABLE IF NOT EXISTS auth_registration_rate_events (
    event_id BIGSERIAL PRIMARY KEY,
    email_digest TEXT NOT NULL,
    source TEXT,
    created_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT auth_registration_rate_events_digest_length CHECK (char_length(email_digest) = 64)
);

CREATE INDEX IF NOT EXISTS auth_registration_rate_events_email_idx
    ON auth_registration_rate_events (email_digest, created_at);
CREATE INDEX IF NOT EXISTS auth_registration_rate_events_source_idx
    ON auth_registration_rate_events (source, created_at);
CREATE INDEX IF NOT EXISTS auth_registration_rate_events_created_idx
    ON auth_registration_rate_events (created_at);
