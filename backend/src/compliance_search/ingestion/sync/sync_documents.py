"""Synchronize document metadata and PDFs from the document API to Supabase."""

import hashlib
from datetime import datetime, timezone

from compliance_search.backend_config import DELETED_DOCUMENT_STATUS, DOCUMENTS_TABLE
from compliance_search.clients.rest.database_api import (
    create_database_session,
    delete_pdf,
    get_table_field,
    insert_table_row,
    pdf_exists,
    upload_pdf,
)
from compliance_search.clients.rest.document_api import download_documents, list_documents
from compliance_search.clients.rest.general_rest_api import start_session

def sync_documents(
    docsUrl: str,
    gatewayKey: str,
    supabaseUrl: str,
    supabaseApiKey: str,
) -> dict[str, int]:
    """Synchronize all document metadata and PDFs to Supabase.

    PDFs are stored in the configured document bucket. Each metadata row is
    upserted by document ID, with ``last_synced_at`` set after its file work
    succeeds.
    """
    documentSession = start_session(gatewayKey)
    databaseSession = create_database_session(supabaseApiKey)
    documentResult = list_documents(documentSession, docsUrl.rstrip("/"))

    downloaded = 0
    skipped = 0
    deleted = 0

    for remoteMetadata in documentResult["documents"]:
        documentId = remoteMetadata.get("id")
        if not documentId:
            raise ValueError("Document API returned a document without an id.")

        # Only the indexer may change the state of the last successful run.
        row = dict(remoteMetadata)
        row.pop("indexed_fingerprint", None)
        row.pop("indexed_chunk_count", None)
        if remoteMetadata.get("status") == DELETED_DOCUMENT_STATUS:
            delete_pdf(
                databaseSession,
                supabaseUrl,
                documentId,
            )

            row["last_synced_at"] = datetime.now(timezone.utc).isoformat()
            insert_table_row(
                databaseSession,
                supabaseUrl,
                DOCUMENTS_TABLE,
                row,
                conflictColumn="id",
            )
            deleted += 1
            continue

        remoteSha256 = remoteMetadata.get("sha256")
        try:
            storedSha256 = get_table_field(
                databaseSession,
                supabaseUrl,
                DOCUMENTS_TABLE,
                "id",
                documentId,
                "sha256",
            )
        except LookupError:
            storedSha256 = None

        shouldDownload = remoteSha256 is None or storedSha256 != remoteSha256
        if not shouldDownload:
            shouldDownload = not pdf_exists(
                databaseSession,
                supabaseUrl,
                documentId,
            )

        if shouldDownload:
            pdfData = download_documents(documentSession, docsUrl.rstrip("/"), documentId)
            downloadedSha256 = hashlib.sha256(pdfData).hexdigest()
            if remoteSha256 is not None and downloadedSha256 != remoteSha256:
                raise ValueError(
                    f"Downloaded PDF hash does not match metadata for {documentId}."
                )
            upload_pdf(
                databaseSession,
                supabaseUrl,
                pdfData,
                documentId,
            )
            downloaded += 1
        else:
            skipped += 1

        row["last_synced_at"] = datetime.now(timezone.utc).isoformat()
        insert_table_row(
            databaseSession,
            supabaseUrl,
            DOCUMENTS_TABLE,
            row,
            conflictColumn="id",
        )

    return {
        "downloaded": downloaded,
        "skipped": skipped,
        "deleted": deleted,
    }
