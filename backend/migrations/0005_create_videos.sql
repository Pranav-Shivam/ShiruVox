-- backend/migrations/0005_create_videos.sql
CREATE TABLE IF NOT EXISTS public.shiruvox_videos (
    id VARCHAR(32) PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL,
    url VARCHAR(512) NOT NULL,
    video_id VARCHAR(32) NOT NULL,
    title VARCHAR(255),
    status VARCHAR(16) NOT NULL DEFAULT 'pending',
    created_by VARCHAR(64),
    updated_by VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS shiruvox_videos_user_idx ON public.shiruvox_videos (user_id);
