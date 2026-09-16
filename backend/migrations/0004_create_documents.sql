CREATE TABLE IF NOT EXISTS public.documents (
    id VARCHAR(32) PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL,
    title VARCHAR(255) NOT NULL,
    filename VARCHAR(255) NOT NULL,
    page_count INTEGER,
    status VARCHAR(16) NOT NULL DEFAULT 'pending',
    created_by VARCHAR(64),
    updated_by VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS public.tags (
    id VARCHAR(32) PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL,
    name VARCHAR(100) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    UNIQUE (user_id, name)
);

CREATE TABLE IF NOT EXISTS public.document_tags (
    document_id VARCHAR(32) NOT NULL REFERENCES public.documents(id),
    tag_id VARCHAR(32) NOT NULL REFERENCES public.tags(id),
    PRIMARY KEY (document_id, tag_id)
);

CREATE INDEX IF NOT EXISTS documents_user_idx ON public.documents (user_id);
