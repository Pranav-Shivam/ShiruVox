CREATE TABLE IF NOT EXISTS public.voice_turns (
    id VARCHAR(32) PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL,
    session_id VARCHAR(32) NOT NULL,
    role VARCHAR(16) NOT NULL,
    content TEXT NOT NULL,
    salience REAL NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS voice_turns_user_session_idx
    ON public.voice_turns (user_id, session_id, created_at);

CREATE TABLE IF NOT EXISTS public.voice_facts (
    id VARCHAR(32) PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL,
    text TEXT NOT NULL,
    source_turn_id VARCHAR(32),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS voice_facts_user_idx
    ON public.voice_facts (user_id, created_at DESC);
