-- backend/migrations/reset.sql
-- Destructive: drops every application table and recreates the current
-- combined schema (equivalent to 0001-0012) from scratch. Does NOT touch
-- public.shiruvox_migrations, so migrations/apply.py's bookkeeping stays
-- intact -- there is nothing left for it to (re)apply after this runs.
-- Run via: python -m migrations.reset

DROP TABLE IF EXISTS public.shiruvox_video_blocks CASCADE;
DROP TABLE IF EXISTS public.shiruvox_videos CASCADE;
DROP TABLE IF EXISTS public.shiruvox_page_summaries CASCADE;
DROP TABLE IF EXISTS public.shiruvox_messages CASCADE;
DROP TABLE IF EXISTS public.shiruvox_conversations CASCADE;
DROP TABLE IF EXISTS public.shiruvox_notes CASCADE;
DROP TABLE IF EXISTS public.shiruvox_document_tags CASCADE;
DROP TABLE IF EXISTS public.shiruvox_tags CASCADE;
DROP TABLE IF EXISTS public.shiruvox_documents CASCADE;
DROP TABLE IF EXISTS public.shiruvox_chunks CASCADE;
DROP TABLE IF EXISTS public.shiruvox_voice_facts CASCADE;
DROP TABLE IF EXISTS public.shiruvox_voice_turns CASCADE;
DROP TABLE IF EXISTS public.shiruvox_audio CASCADE;
DROP TABLE IF EXISTS public.shiruvox_users CASCADE;

CREATE TABLE public.shiruvox_users (
    id VARCHAR(32) PRIMARY KEY,
    email VARCHAR(255) NOT NULL,
    password_hash TEXT NOT NULL,
    created_by VARCHAR(64),
    updated_by VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ
);
CREATE UNIQUE INDEX shiruvox_users_email_unique_active ON public.shiruvox_users (email) WHERE deleted_at IS NULL;

CREATE TABLE public.shiruvox_chunks (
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
CREATE INDEX shiruvox_chunks_search_vector_idx ON public.shiruvox_chunks USING GIN (search_vector);
CREATE INDEX shiruvox_chunks_source_idx ON public.shiruvox_chunks (source_type, source_id);

CREATE TABLE public.shiruvox_documents (
    id VARCHAR(32) PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL,
    title VARCHAR(255) NOT NULL,
    filename VARCHAR(255) NOT NULL,
    page_count INTEGER,
    status VARCHAR(16) NOT NULL DEFAULT 'pending',
    storage_path TEXT,
    created_by VARCHAR(64),
    updated_by VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ
);
CREATE INDEX shiruvox_documents_user_idx ON public.shiruvox_documents (user_id);

CREATE TABLE public.shiruvox_tags (
    id VARCHAR(32) PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL,
    name VARCHAR(100) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    UNIQUE (user_id, name)
);

CREATE TABLE public.shiruvox_document_tags (
    document_id VARCHAR(32) NOT NULL REFERENCES public.shiruvox_documents(id),
    tag_id VARCHAR(32) NOT NULL REFERENCES public.shiruvox_tags(id),
    PRIMARY KEY (document_id, tag_id)
);

CREATE TABLE public.shiruvox_videos (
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
CREATE INDEX shiruvox_videos_user_idx ON public.shiruvox_videos (user_id);

CREATE TABLE public.shiruvox_video_blocks (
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
CREATE INDEX shiruvox_video_blocks_video_idx ON public.shiruvox_video_blocks (video_id);

CREATE TABLE public.shiruvox_page_summaries (
    id VARCHAR(32) PRIMARY KEY,
    document_id VARCHAR(32) NOT NULL REFERENCES public.shiruvox_documents(id),
    page_number INTEGER NOT NULL,
    extracted_info TEXT NOT NULL DEFAULT '',
    explained_simple TEXT NOT NULL,
    key_terms TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (document_id, page_number)
);

CREATE TABLE public.shiruvox_conversations (
    id VARCHAR(32) PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL,
    source_type VARCHAR(16) NOT NULL,
    source_id VARCHAR(32) NOT NULL,
    created_by VARCHAR(64),
    updated_by VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    UNIQUE (user_id, source_type, source_id)
);

CREATE TABLE public.shiruvox_messages (
    id VARCHAR(32) PRIMARY KEY,
    conversation_id VARCHAR(32) NOT NULL REFERENCES public.shiruvox_conversations(id),
    role VARCHAR(16) NOT NULL,
    persona_id VARCHAR(32),
    content TEXT NOT NULL,
    citations JSONB NOT NULL DEFAULT '[]',
    status VARCHAR(16) NOT NULL DEFAULT 'ok',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX shiruvox_messages_conversation_idx ON public.shiruvox_messages (conversation_id, created_at);

CREATE TABLE public.shiruvox_notes (
    id VARCHAR(32) PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL,
    source_type VARCHAR(16) NOT NULL,
    source_id VARCHAR(32) NOT NULL,
    content TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, source_type, source_id)
);

CREATE TABLE public.shiruvox_voice_turns (
    id VARCHAR(32) PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL,
    session_id VARCHAR(32) NOT NULL,
    role VARCHAR(16) NOT NULL,
    content TEXT NOT NULL,
    salience REAL NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX shiruvox_voice_turns_user_session_idx ON public.shiruvox_voice_turns (user_id, session_id, created_at);

CREATE TABLE public.shiruvox_voice_facts (
    id VARCHAR(32) PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL,
    text TEXT NOT NULL,
    source_turn_id VARCHAR(32),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX shiruvox_voice_facts_user_idx ON public.shiruvox_voice_facts (user_id, created_at DESC);

CREATE TABLE public.shiruvox_audio (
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
CREATE INDEX shiruvox_audio_user_idx ON public.shiruvox_audio (user_id);
