CREATE TABLE IF NOT EXISTS public.shiruvox_notes (
    id VARCHAR(32) PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL,
    source_type VARCHAR(16) NOT NULL,
    source_id VARCHAR(32) NOT NULL,
    content TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, source_type, source_id)
);
