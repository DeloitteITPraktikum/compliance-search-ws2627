# Automatic document synchronization

Related Jira ticket: DEL-76.

## Schedule

The GitHub Actions workflow refresh_search_data runs daily at
00:00 UTC and supports manual execution.

## Processing

1. Synchronize document metadata and PDFs from the document API.
2. Compare document hashes to avoid unnecessary downloads.
3. Identify new, changed or incompletely processed documents.
4. Parse and chunk documents that require processing.
5. Update stored chunks and remove obsolete chunks.
6. Record the successful processing fingerprint.

Unchanged, successfully processed documents are skipped.

## Database schema

The documents.chunked_fingerprint column stores the last successful
processing fingerprint, including the document version and chunk
identifiers and text hashes.

The documents.last_synced_at column records successful document
synchronization, not necessarily successful chunk processing.

The chunks.unit_type constraint supports:

- article
- recital
- annex
- paragraph
- module
- chapter

## Error handling

Download, parsing and chunking failures are logged.
Detected processing or storage failures cause the workflow to fail.
The existing GitHub Actions notification step reports failures
through GitHub Issues.

## Pipeline version

Increase PIPELINE_VERSION in update_chunks.py when parsing or
chunking behaviour changes.

## Deployment

Apply the required database migrations before enabling the
updated synchronization code.

The first synchronization after deployment may reprocess all
documents because existing processing fingerprints are absent
or use an older version.

Verify successful workflow execution and document coverage
after deployment.
