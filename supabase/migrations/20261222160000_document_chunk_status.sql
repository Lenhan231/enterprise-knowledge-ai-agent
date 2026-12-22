-- 'disabled' leaves a passage out of every search; the live database already has this column.
ALTER TABLE public.document_chunks ADD COLUMN IF NOT EXISTS status text DEFAULT 'active';
