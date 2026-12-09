"""Incrementally update chunks in Supabase from active documents.

The nightly job (ingestion/sync/refresh_search_data.py) calls updateChunks after
the document sync. Run it on its own to rebuild the chunks without syncing the
documents again:

    uv run --env-file setup/.env --project backend python backend/src/compliance_search/ingestion/sync/update_chunks.py

WARNING: This writes to the Supabase table ``chunks`` that the live app searches.

Needs SUPABASE_URL and SUPABASE_API_KEY. GATEWAY_KEY is used for the embeddings.
"""
from typing import Any
import hashlib
import json
import os
import sys

from compliance_search.clients.openai.general_openai_api import createOpenAIClient
from compliance_search.clients.rest.general_rest_api import startSession
from compliance_search.clients.rest.database_api import (
    downloadPdf,
    updateTableField,
)
from compliance_search.ingestion.downloading.download import (
    loadActiveDocuments,
    SUPPORTED_DOC_TYPES,
)
from compliance_search.ingestion.indexing.store_chunks import (
    updateAllChunks,
    loadStoredChunks,
)
from compliance_search.ingestion.chunking.main import chunkDocument
from compliance_search.ingestion.parsing.main import parseDocument
from compliance_search.ingestion.models.documents import DownloadedDocument


# Increase this version when parsing or chunking behaviour changes.
PIPELINE_VERSION = "2"


def documentFingerprint(metadata: dict[str, Any]) -> str:
    """Identify the document version used for chunk processing."""
    relevant = {
        key: value
        for key, value in metadata.items()
        if key not in {"last_synced_at", "chunked_fingerprint"}
    }
    payload = json.dumps(
        {
            "metadata": relevant,
            "pipeline_version": PIPELINE_VERSION,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def processingFingerprint(metadata, chunkSignatures):
    """Fingerprint the document version and its expected chunks."""
    payload = json.dumps(
        [documentFingerprint(metadata), sorted(chunkSignatures)],
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def updateChunks(
    supabaseUrl: str,
    supabaseApiKey: str,
    gatewayKey: str | None = None,
) -> dict[str, Any]:
    """Process new and changed documents and remove inactive chunks."""
    session = startSession(
        supabaseApiKey,
        headers={"apikey": supabaseApiKey},
    )

    embeddingClient = createOpenAIClient(apiKey=gatewayKey)
    documents = loadActiveDocuments(session, supabaseUrl)
    stored = loadStoredChunks(session, supabaseUrl)

    storedSignatures = {}
    for chunkId, row in stored.items():
        storedSignatures.setdefault(row["document_id"], []).append(
            (chunkId, row["text_hash"])
        )

    chunks = []
    processed = {}
    skipped = 0
    unsupported = 0
    failed = 0

    for metadata in documents:
        documentId = metadata["id"]

        if metadata.get("doc_type") not in SUPPORTED_DOC_TYPES:
            unsupported += 1
            continue

        signatures = storedSignatures.get(documentId, [])
        fingerprint = processingFingerprint(metadata, signatures)

        if (
            metadata.get("sha256")
            and metadata.get("chunked_fingerprint") == fingerprint
            and signatures
        ):
            skipped += 1
            print(f"{documentId}: unchanged, skipped")
            continue

        try:
            pdfBytes = downloadPdf(
                session,
                supabaseUrl,
                documentId,
            )

            expectedHash = metadata.get("sha256")
            if expectedHash and (
                hashlib.sha256(pdfBytes).hexdigest() != expectedHash
            ):
                raise ValueError("PDF hash does not match metadata")

            document = DownloadedDocument(
                metadata=metadata,
                pdf_bytes=pdfBytes,
            )

            parsed = parseDocument(document)
            documentChunks = chunkDocument(parsed)

            chunks.extend(documentChunks)
            processed[documentId] = processingFingerprint(
                metadata,
                [(chunk.chunk_id, chunk.text_hash)
                 for chunk in documentChunks],
            )

        except Exception as error:
            failed += 1
            print(f"ERROR: could not process {documentId}: {error}")

    # Also removes chunks belonging to inactive documents.
    chunkReport = updateAllChunks(
        session,
        supabaseUrl,
        embeddingClient,
        chunks,
    )

    # Only mark documents as processed after successful storage.
    if not chunkReport["documents_failed"]:
        for documentId, fingerprint in processed.items():
            try:
                rows = updateTableField(
                    session,
                    supabaseUrl,
                    "documents",
                    "id",
                    documentId,
                    "chunked_fingerprint",
                    fingerprint,
                )
                if len(rows) != 1:
                    raise RuntimeError("Processing state was not saved")
            except Exception as error:
                failed += 1
                print(f"ERROR: could not mark {documentId}: {error}")

    report = {
        "documents_processed": len(processed),
        "documents_skipped": skipped,
        "documents_unsupported": unsupported,
        "documents_processing_failed": failed,
        "chunks": chunkReport,
    }

    if failed or chunkReport["documents_failed"]:
        print(json.dumps(report, indent=2))
        raise RuntimeError("Document or chunk update failed")

    return report


def main() -> int:
    """Run the in-memory chunk update from environment variables."""

    supabaseUrl = os.environ.get("SUPABASE_URL")
    supabaseApiKey = os.environ.get("SUPABASE_API_KEY")
    gatewayKey = os.environ.get("GATEWAY_KEY")

    if not supabaseUrl:
        print("SUPABASE_URL is missing. Add it to setup/.env.")
        return 1

    if not supabaseApiKey:
        print("SUPABASE_API_KEY is missing. Add it to setup/.env.")
        return 1

    try:
        report = updateChunks(
            supabaseUrl=supabaseUrl,
            supabaseApiKey=supabaseApiKey,
            gatewayKey=gatewayKey,
        )
    except Exception as error:
        print(f"In-memory chunk update failed: {error}")
        return 1

    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())