-- Ausgangsschema der Tabelle chunks. Die Migration 20261209170100 ergänzt
-- paragraph, module und chapter für Leitlinien und Rundschreiben.
--
-- Die Spalten entsprechen den Feldern von Chunk in
-- backend/src/compliance_search/models.py, dazu kommt
-- embedding_vector. Beschrieben in docs/decisions/0011-database-schema.md.
-- Geschrieben wird die Tabelle von backend/src/compliance_search/ingestion/indexing/store_chunks.py.
--
-- Voraussetzung: die Tabelle documents existiert (Fremdschlüssel document_id).
-- Stand: abgeglichen mit der Supabase-Datenbank am 03.12.2026.

-- pgvector für den Spaltentyp vector, Supabase legt Erweiterungen in extensions ab
create extension if not exists vector with schema extensions;

create table chunks (
  -- "<document_id>#<unit key>#part-<n>"
  chunk_id text primary key,

  -- Dokument, aus dem der Chunk stammt; ein Dokument mit Chunks lässt sich
  -- nicht löschen, erst müssen seine Chunks weg
  document_id text not null references documents (id) on delete restrict,
  family_id text,
  version text,            -- version_date des Dokuments, z. B. "2024-10-23"
  language text check (language in ('DE', 'EN')),
  doc_type text,

  -- Stelle im Dokument
  unit_type text check (unit_type in ('article', 'recital', 'annex')),
  label text,              -- "Article 5" / "Recital 12" / "Annex III"
  chunk_part integer,      -- Teil Nummer n der Einheit, ab 1
  chunk_count integer,     -- in wie viele Teile die Einheit zerlegt wurde
  title text,
  headings text[],         -- Überschriften darüber, die äußerste zuerst

  page_start integer,
  page_end integer,

  -- Text für Zitate und Text, aus dem das Embedding erzeugt wird
  text text,
  embedding_text text,

  chunker_version text,
  text_hash text,          -- sha256 von embedding_text

  -- Embedding von embedding_text (qwen3-embedding, 1024 Dimensionen)
  embedding_vector extensions.vector(1024)
);

-- RLS an und keine Policy: über den öffentlichen Schlüssel (anon) kommt
-- niemand an die Tabelle, nur das Backend mit dem service_role-Schlüssel.
alter table chunks enable row level security;
