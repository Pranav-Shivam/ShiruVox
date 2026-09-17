-- backend/migrations/0006_create_page_summaries.sql
CREATE TABLE IF NOT EXISTS public.shiruvox_page_summaries (
    id VARCHAR(32) PRIMARY KEY,
    document_id VARCHAR(32) NOT NULL REFERENCES public.shiruvox_documents(id),
    page_number INTEGER NOT NULL,
    explanation TEXT NOT NULL,
    key_terms TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (document_id, page_number)
);
