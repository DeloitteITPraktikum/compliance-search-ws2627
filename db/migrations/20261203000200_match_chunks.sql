-- Vektorsuche: gibt die Chunks zurück, deren Embedding am ähnlichsten zum
-- übergebenen Vektor ist (Kosinus-Ähnlichkeit, der ähnlichste zuerst).
--
-- Aufgerufen von backend/src/compliance_search/retrieval/vector_search.py
-- über die Supabase-REST-API (/rest/v1/rpc/match_chunks). Die Parameternamen
-- müssen zu den JSON-Schlüsseln dort passen. Keine Default-Werte: Trefferzahl
-- und Mindestähnlichkeit stehen nur im Python-Code (MATCH_COUNT, MIN_SIMILARITY).
--
-- Voraussetzung: pgvector ist aktiv und die Tabelle chunks hat die Spalte
-- embedding_vector vom Typ vector(1024).

create function match_chunks(
  query_embedding vector(1024),
  match_count int,
  min_similarity float
)
returns table (
  chunk_id text,
  similarity float
)
language sql
stable
set search_path = public, extensions
as $$
  select
    chunks.chunk_id,
    -- <=> ist der Kosinus-Abstand, 1 - Abstand ergibt die Ähnlichkeit
    1 - (chunks.embedding_vector <=> query_embedding) as similarity
  from chunks
  where chunks.embedding_vector is not null
    and 1 - (chunks.embedding_vector <=> query_embedding) >= min_similarity
  order by chunks.embedding_vector <=> query_embedding
  limit match_count;
$$;
