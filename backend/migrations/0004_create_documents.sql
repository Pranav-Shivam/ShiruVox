CREATE TABLE IF NOT EXISTS public.shiruvox_documents (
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

CREATE TABLE IF NOT EXISTS public.shiruvox_tags (
    id VARCHAR(32) PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL,
    name VARCHAR(100) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    UNIQUE (user_id, name)
);

CREATE TABLE IF NOT EXISTS public.shiruvox_document_tags (
    document_id VARCHAR(32) NOT NULL REFERENCES public.shiruvox_documents(id),
    tag_id VARCHAR(32) NOT NULL REFERENCES public.shiruvox_tags(id),
    PRIMARY KEY (document_id, tag_id)
);

CREATE INDEX IF NOT EXISTS shiruvox_documents_user_idx ON public.shiruvox_documents (user_id);
