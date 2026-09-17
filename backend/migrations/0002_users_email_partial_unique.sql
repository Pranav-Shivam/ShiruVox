ALTER TABLE public.shiruvox_users DROP CONSTRAINT IF EXISTS users_email_key;

CREATE UNIQUE INDEX IF NOT EXISTS shiruvox_users_email_unique_active ON public.shiruvox_users (email) WHERE deleted_at IS NULL;
