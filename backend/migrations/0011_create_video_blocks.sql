-- backend/migrations/0011_create_video_blocks.sql
CREATE TABLE IF NOT EXISTS public.shiruvox_video_blocks (
    id VARCHAR(32) PRIMARY KEY,
    video_id VARCHAR(32) NOT NULL REFERENCES public.shiruvox_videos(id),
    block_number INTEGER NOT NULL,
    start_seconds DOUBLE PRECISION,
    end_seconds DOUBLE PRECISION,
    explanation TEXT NOT NULL,
    key_terms TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (video_id, block_number)
);

CREATE INDEX IF NOT EXISTS shiruvox_video_blocks_video_idx ON public.shiruvox_video_blocks (video_id);
