"""Synchronize document metadata and PDFs with Supabase."""

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from compliance_search.clients.rest.database_api import (
    deletePdf,
    getTableField,
    insertTableRow,
    pdfExists,
    uploadPdf,
)
from compliance_search.clients.rest.document_api import downloadDocuments, listDocuments
from compliance_search.clients.rest.general_rest_api import startSession
from compliance_search.clients.clients_config import (
    loadDatabaseApiSettings,
    loadDocumentApiSettings,
)
from compliance_search.ingestion.sync.update_chunks_in_memory import updateChunksInMemory

DOCUMENTS_TABLE = "documents"


def syncDocuments(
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
    documentSession = startSession(gatewayKey)
    databaseSession = startSession(
        supabaseApiKey,
        headers={"apikey": supabaseApiKey},
    )
    documentResult = listDocuments(documentSession, docsUrl.rstrip("/"))

    downloaded = 0
    skipped = 0
    deleted = 0

    for remoteMetadata in documentResult["documents"]:
        documentId = remoteMetadata.get("id")
        if not documentId:
            raise ValueError("Document API returned a document without an id.")

        if remoteMetadata.get("status") == "deleted":
            deletePdf(
                databaseSession,
                supabaseUrl,
                documentId,
            )

            row = dict(remoteMetadata)
            row["last_synced_at"] = datetime.now(timezone.utc).isoformat()
            insertTableRow(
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
            storedSha256 = getTableField(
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
            shouldDownload = not pdfExists(
                databaseSession,
                supabaseUrl,
                documentId,
            )

        if shouldDownload:
            pdfData = downloadDocuments(documentSession, docsUrl.rstrip("/"), documentId)
            downloadedSha256 = hashlib.sha256(pdfData).hexdigest()
            if remoteSha256 is not None and downloadedSha256 != remoteSha256:
                raise ValueError(
                    f"Downloaded PDF hash does not match metadata for {documentId}."
                )
            uploadPdf(
                databaseSession,
                supabaseUrl,
                pdfData,
                documentId,
            )
            downloaded += 1
        else:
            skipped += 1

        row: dict[str, Any] = dict(remoteMetadata)
        row["last_synced_at"] = datetime.now(timezone.utc).isoformat()
        insertTableRow(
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


def main() -> None:
    documentSettings = loadDocumentApiSettings()
    databaseSettings = loadDatabaseApiSettings()
    if not documentSettings.gatewayKey:
        raise RuntimeError("GATEWAY_KEY fehlt!")
    if not databaseSettings.supabaseApiKey:
        raise RuntimeError("SUPABASE_API_KEY fehlt!")

    syncReport = syncDocuments(
        documentSettings.docsUrl,
        documentSettings.gatewayKey,
        databaseSettings.supabaseUrl,
        databaseSettings.supabaseApiKey,
    )
    print(json.dumps(syncReport, indent=2, ensure_ascii=False))
        
    # Bring the chunks in line with the synchronized documents (DEL-102),
    # without writing PDFs, parsed lines or chunks to local files.
    chunkReport = updateChunksInMemory(
        databaseSettings.supabaseUrl,
        databaseSettings.supabaseApiKey,
        documentSettings.gatewayKey,
    )
    print(json.dumps(chunkReport, indent=2, ensure_ascii=False))
        


if __name__ == "__main__":
    main()