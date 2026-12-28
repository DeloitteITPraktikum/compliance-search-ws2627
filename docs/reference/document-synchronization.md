# Automatic document synchronization

Related Jira tickets: DEL-76, DEL-115 and DEL-146.

## Schedule

The refresh_search_data workflow runs daily at 00:00 UTC
and supports manual execution.

## Incremental chunk synchronization

The documents.indexed_fingerprint column records the
document version that was successfully processed.

The SHA-256 fingerprint includes:

- PDF SHA-256
- version_date, which citations use as the version
- CHUNKER_VERSION

Other metadata does not affect the fingerprint. If only the title,
family_id, language or doc_type changes, stored chunks keep the old values
until the document is processed again. Use `--force` to refresh them.

Each run lists all documents from the document API and saves their metadata.
The indexer then computes the fingerprint from that metadata and compares it
with the stored one. Whether a PDF is downloaded again from the document API
depends on `sha256` alone.

Before downloading a PDF from Supabase, the indexer checks that the
document has a PDF hash, its fingerprint matches, and the number of stored
chunks equals the positive `documents.indexed_chunk_count` saved on the
last successful run. A missing count or a mismatch triggers reprocessing.
This catches missing or extra chunks, but cannot detect a replacement that
keeps the count unchanged.

The nightly job creates a Docling converter only when a PDF needs parsing
and reuses it for the rest of the run. The standalone parser also shares a
converter across its batch and still processes every local PDF.

Increase CHUNKER_VERSION when parsing or chunking
behaviour changes.

## Forced reprocessing

Both update_chunks.py and refresh_search_data.py accept
the optional --force CLI flag.

With --force, all active supported documents are downloaded,
parsed and chunked again, even if their fingerprints match.

Without --force, the normal incremental behaviour is unchanged.

Existing unchanged chunks may still reuse their embeddings.
Fingerprints are only written after successful chunk storage.

If forced processing fails for a previously indexed document,
the previous successful fingerprint is preserved.
Retry with --force if necessary.

Use this option deliberately: it may be time-consuming,
consume API resources and modify the live database.

## Chunk storage

The indexer processes one active document at a time. It generates all
embeddings needed for new chunks and changes to `text_hash` or
`chunker_version` before writing any chunks for that document.

1. The indexer inserts or updates chunks by `chunk_id` in batches of up to
   100 rows per Supabase request. For example, 250 new chunks in one
   document take three requests (100, 100 and 50).
2. For metadata-only changes, it patches each chunk separately and keeps
   the existing vector. This includes changes to page references and version dates.
3. Once all writes succeed, it deletes obsolete chunks in batches of up to
   100 distinct `chunk_id` values per request.

The [database client](../../backend/src/compliance_search/clients/rest/database_api.py)
sets both limits with `BULK_REQUEST_BATCH_SIZE`. Embedding requests have
their own batch size. Bulk writes and deletes use `return=minimal` so
Supabase does not send chunk text and vectors back to the indexer.

The indexer saves the fingerprint and chunk count in a single update after
all writes and removals for the document succeed. Each request commits
independently. If a batch fails, earlier successful batches remain in the
database, and the indexer stops processing that document without updating
its fingerprint or count. The next sync retries documents that still need indexing.

Document status decides what is kept and what search can return:

| Status | PDF | Chunks | Searchable |
|---|---|---|---|
| `active` | Kept in sync | Created and updated | Yes |
| `superseded`, `repealed` | Kept in sync | Existing chunks stay unchanged, none are created | No |
| `deleted` | Removed | Removed | No |

The database function `match_chunks` returns only chunks of active documents.
If an outdated document becomes active again, its chunks are searchable at
once. The indexer reprocesses it only if its fingerprint or chunk count differs.

Even on an otherwise idle run, the indexer removes all chunks for each
deleted document in one request filtered by `document_id`. If one deletion
fails, the indexer reports that document and continues with the others.

Document metadata upserts exclude both indexing fields.

## Error handling and status

Processing failures are logged and cause the workflow
to fail. GitHub Actions reports workflow failures
through GitHub Issues.

The last_synced_at field tracks document synchronization,
not necessarily successful chunk processing.

## Deployment

For an existing Supabase database with the original tables, run the missing migrations in order in the SQL Editor before starting the updated job. Keep existing tables and rows.

1. [Add the document fingerprint](../../db/migrations/20261209170000_add_indexed_fingerprint.sql).
2. [Extend the chunk unit types](../../db/migrations/20261209170100_extend_chunk_unit_types.sql). The check now accepts guideline paragraphs, MaRisk modules and BAIT/VAIT chapters alongside articles, recitals and annexes.
3. [Add the expected document chunk count](../../db/migrations/20261212120000_add_indexed_chunk_count.sql). This counts all chunks of one PDF. The separate `chunks.chunk_count` counts parts of one citable unit.
4. [Search only active documents](../../db/migrations/20261229120000_match_active_chunks.sql). Run this before deploying the job that keeps outdated chunks. Otherwise superseded and repealed rules can appear in answers.

The reduced fingerprint (DEL-146) makes the first refresh parse every supported active document once. Embeddings of unchanged chunks are reused.

Chunker version 5 rejoins words split across PDF lines at soft hyphens. The first refresh reprocesses supported active documents with older fingerprints or missing counts. It regenerates embeddings for all older-version chunks, even when their text is unchanged. Leave existing version values intact so the job can detect them. No schema migration, manual reset or `--force` is needed for this change.

Verify document coverage and confirm that a second run
without changes skips previously processed documents.
