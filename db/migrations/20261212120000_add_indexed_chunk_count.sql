-- Leave existing rows NULL until their chunks have been checked by a successful sync.
alter table public.documents
add column if not exists indexed_chunk_count integer check (indexed_chunk_count > 0);
