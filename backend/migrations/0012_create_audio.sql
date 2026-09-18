-- backend/migrations/0012_create_audio.sql
CREATE TABLE IF NOT EXISTS public.shiruvox_audio (
    id VARCHAR(32) PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL,
    filename VARCHAR(255) NOT NULL,
    storage_path TEXT,
    duration_seconds DOUBLE PRECISION,
    status VARCHAR(16) NOT NULL DEFAULT 'pending',
    created_by VARCHAR(64),
    updated_by VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS shiruvox_audio_user_idx ON public.shiruvox_audio (user_id);
