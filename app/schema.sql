-- One row per short link. IF NOT EXISTS makes this safe to run again and again.
CREATE TABLE IF NOT EXISTS links (
    code       TEXT        PRIMARY KEY,             -- The short part, like "aB3xY9z"
    url        TEXT        NOT NULL,                -- Where the link goes
    clicks     BIGINT      NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ                          -- Empty means it never expires
);
