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

Unchanged documents with existing chunks are skipped
before PDF download, parsing and chunking.

New documents, changed documents and documents without
stored chunks are processed.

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

The text_hash and chunker_version determine which
chunks need to be updated.

The fingerprint is updated only after successful
chunk storage for the individual document.

Failed documents are retried during the next sync.

Inactive documents lose their chunks even if no active
documents require processing.

Document metadata upserts exclude indexed_fingerprint
to preserve the last successful processing state.

## Error handling and status

Processing failures are logged and cause the workflow
to fail. GitHub Actions reports workflow failures
through GitHub Issues.

The last_synced_at field tracks document synchronization,
not necessarily successful chunk processing.

## Deployment

Apply the indexed_fingerprint migration before enabling
the updated synchronization code.

The first run may process all active supported documents
because existing fingerprints are initially NULL.

Verify document coverage and confirm that a second run
without changes skips previously processed documents.
