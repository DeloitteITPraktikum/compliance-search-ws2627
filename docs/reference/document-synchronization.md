# Automatic document synchronization

Related Jira tickets: DEL-76 and DEL-115.

## Schedule

The refresh_search_data workflow runs daily at 00:00 UTC
and supports manual execution.

## Incremental chunk synchronization

The documents.indexed_fingerprint column records the
document version that was successfully processed.

The SHA-256 fingerprint includes:

- PDF SHA-256
- CHUNKER_VERSION
- title
- family_id
- version_date
- language
- doc_type

Unrelated metadata, including corrected_by, outdated_by
and last_synced_at, does not affect the fingerprint.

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

New chunks and changes to `text_hash` or `chunker_version` require
embeddings. When only metadata changes, the indexer patches the changed
fields, including page references and version dates, and keeps the vector.

The indexer saves the fingerprint and chunk count in a single update
after all writes and removals for that document have succeeded.

Failed documents are retried during the next sync.

Inactive documents lose their chunks even if no active
documents require processing.

Document metadata upserts exclude both indexing fields.

## Error handling and status

Processing failures are logged and cause the workflow
to fail. GitHub Actions reports workflow failures
through GitHub Issues.

The last_synced_at field tracks document synchronization,
not necessarily successful chunk processing.

## Deployment

Apply the [fingerprint migration](../../db/migrations/20261209170000_add_indexed_fingerprint.sql)
and the [chunk count migration](../../db/migrations/20261212120000_add_indexed_chunk_count.sql)
before enabling the updated synchronization code.

The first run rechecks all active supported documents with a NULL count,
including those with existing fingerprints. This also repairs stale citations.

Verify document coverage and confirm that a second run
without changes skips previously processed documents.
