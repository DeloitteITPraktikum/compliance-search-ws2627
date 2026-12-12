-- Tabelle documents: ein Dokument (eine PDF in einer Sprache) pro Zeile.
--
-- Die Spalten entsprechen den Metadaten, die die Dokument-API liefert
-- (Beispiele in data/metadata/*.json), dazu kommt last_synced_at.
-- ingestion/sync/sync_documents.py aktualisiert die Metadaten per Upsert auf id.
-- Die Migrationen 20261209170000 und 20261212120000 ergänzen indexed_fingerprint
-- und indexed_chunk_count. Nur der Indexer aktualisiert diese beiden Felder.
-- Beschrieben in docs/decisions/0011-database-schema.md.
--
-- Stand: abgeglichen mit der Supabase-Datenbank am 03.12.2026.

create table documents (
  -- "<family_id>_<language>", z. B. "32024R1689_EN"
  id text primary key,
  family_id text,
  language text,
  title text,
  doc_type text,           -- z. B. "regulation", "delegated_regulation", "circular"
  version_date text,       -- z. B. "2024-06-13"
  status text,             -- z. B. "active", "deleted"

  -- die PDF-Datei
  sha256 text,
  pages bigint,
  size_bytes bigint,
  source_url text,
  attribution text,
  binding_note text,

  -- Beziehungen zu anderen Dokumenten; die API liefert Listen von
  -- Dokument-IDs, gespeichert werden sie als Text
  supersedes text,
  superseded_by text,
  corrects text,
  corrected_by text,
  repealed_by text,
  outdated_by text,
  corrects_articles text,

  updated_at timestamptz,      -- letzte Änderung laut Dokument-API
  last_synced_at timestamptz   -- letzter erfolgreicher Sync bei uns
);

-- RLS an und keine Policy: über den öffentlichen Schlüssel (anon) kommt
-- niemand an die Tabelle, nur das Backend mit dem service_role-Schlüssel.
alter table documents enable row level security;
