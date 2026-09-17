-- backend/migrations/0007_create_conversations.sql
CREATE TABLE IF NOT EXISTS public.shiruvox_conversations (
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

CREATE TABLE IF NOT EXISTS public.shiruvox_messages (
    id VARCHAR(32) PRIMARY KEY,
    conversation_id VARCHAR(32) NOT NULL REFERENCES public.shiruvox_conversations(id),
    role VARCHAR(16) NOT NULL,
    persona_id VARCHAR(32),
    content TEXT NOT NULL,
    citations JSONB NOT NULL DEFAULT '[]',
    status VARCHAR(16) NOT NULL DEFAULT 'ok',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS shiruvox_messages_conversation_idx ON public.shiruvox_messages (conversation_id, created_at);
