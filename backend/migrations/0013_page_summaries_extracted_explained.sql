-- backend/migrations/0013_page_summaries_extracted_explained.sql
-- Study notes are now generated eagerly at ingestion (one LLM call per page,
-- not lazily per view), and split into a faithful extraction vs. a plain-
-- language explanation instead of one combined "explanation" field.
ALTER TABLE public.shiruvox_page_summaries ADD COLUMN IF NOT EXISTS extracted_info TEXT NOT NULL DEFAULT '';
ALTER TABLE public.shiruvox_page_summaries ADD COLUMN IF NOT EXISTS explained_simple TEXT;
UPDATE public.shiruvox_page_summaries SET explained_simple = explanation WHERE explained_simple IS NULL;
ALTER TABLE public.shiruvox_page_summaries ALTER COLUMN explained_simple SET NOT NULL;
ALTER TABLE public.shiruvox_page_summaries DROP COLUMN explanation;
