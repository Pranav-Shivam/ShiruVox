CREATE TABLE IF NOT EXISTS public.shiruvox_chunks (
    id VARCHAR(32) PRIMARY KEY,
    source_type VARCHAR(16) NOT NULL,
    source_id VARCHAR(32) NOT NULL,
    position INTEGER NOT NULL,
    page_number INTEGER,
    timestamp_seconds NUMERIC,
    text TEXT NOT NULL,
    search_vector TSVECTOR NOT NULL,
    created_by VARCHAR(64),
    updated_by VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS shiruvox_chunks_search_vector_idx ON public.shiruvox_chunks USING GIN (search_vector);
CREATE INDEX IF NOT EXISTS shiruvox_chunks_source_idx ON public.shiruvox_chunks (source_type, source_id);
