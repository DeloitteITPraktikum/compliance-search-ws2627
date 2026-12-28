-- Vektorsuche nur in aktiven Dokumenten.
--
-- Der Sync behält die Chunks ersetzter (superseded) und aufgehobener (repealed)
-- Dokumente. Ohne diesen Filter könnten veraltete Regeln in Antworten erscheinen.
-- Der Filter steht vor dem limit, damit veraltete Chunks keine Treffer verdrängen.
--
-- Ersetzt die Funktion aus 20261203000200_match_chunks.sql, Parameter und
-- Rückgabe bleiben gleich. Vor dem zugehörigen Backend-Code ausführen.

create or replace function match_chunks(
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
  join documents on documents.id = chunks.document_id
  where documents.status = 'active'
    and chunks.embedding_vector is not null
    and 1 - (chunks.embedding_vector <=> query_embedding) >= min_similarity
  order by chunks.embedding_vector <=> query_embedding
  limit match_count;
$$;
