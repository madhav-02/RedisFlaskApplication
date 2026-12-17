-- One row per short link. IF NOT EXISTS makes this safe to run again and again.
CREATE TABLE IF NOT EXISTS links (
    code       TEXT        PRIMARY KEY,             -- The short part, like "aB3xY9z"
    url        TEXT        NOT NULL,                -- Where the link goes
    clicks     BIGINT      NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ                          -- Empty means it never expires
);

-- Lets Postgres find expired links without reading the whole table. Links that
-- never expire are left out, which keeps the index small.
CREATE INDEX IF NOT EXISTS links_expires_at ON links (expires_at)
    WHERE expires_at IS NOT NULL;
