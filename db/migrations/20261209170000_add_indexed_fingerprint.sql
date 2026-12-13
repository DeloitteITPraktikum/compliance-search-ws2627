-- Track the last successfully processed document version.
alter table public.documents
add column if not exists indexed_fingerprint text;
