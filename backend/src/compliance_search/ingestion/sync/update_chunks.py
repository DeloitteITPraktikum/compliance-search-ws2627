"""Incrementally update chunks in Supabase from active documents.

The nightly job (ingestion/sync/refresh_search_data.py) calls updateChunks after
the document sync. Run it on its own to rebuild the chunks without syncing the
documents again:

    uv run --env-file setup/.env --project backend python backend/src/compliance_search/ingestion/sync/update_chunks.py

WARNING: This writes to the Supabase table ``chunks`` that the live app searches.

Needs SUPABASE_URL and SUPABASE_API_KEY. GATEWAY_KEY is used for the embeddings.
"""
import argparse
import hashlib
import json
import os
import sys
from collections import Counter
from typing import Any

import requests

from compliance_search.clients.openai.general_openai_api import createOpenAIClient
from compliance_search.clients.rest.database_api import downloadPdf, updateTableFields
from compliance_search.clients.rest.general_rest_api import startSession
from compliance_search.ingestion.chunking import chunks as chunking
from compliance_search.ingestion.chunking.main import chunkDocument
from compliance_search.ingestion.downloading.download import SUPPORTED_DOC_TYPES, loadActiveDocuments
from compliance_search.ingestion.indexing.store_chunks import (
    ACTIVE,
    loadDocumentStatuses,
    loadStoredChunks,
    recordChunkUpdate,
    removeInactiveChunks,
    updateDocument,
)
from compliance_search.ingestion.models.documents import DownloadedDocument
from compliance_search.ingestion.parsing.main import parseDocument
from compliance_search.ingestion.parsing.parser import create_converter


def documentFingerprint(metadata: dict[str, Any]) -> str:
    """Identify the PDF and chunk-relevant metadata."""
    fields = (
        "sha256", "title", "family_id",
        "version_date", "language", "doc_type",
    )
    payload = {
        "metadata": {key: metadata.get(key) for key in fields},
        "chunker_version": chunking.CHUNKER_VERSION,
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def isIndexed(metadata: dict[str, Any], fingerprint: str, storedCount: int) -> bool:
    """Only skip a verified PDF with the expected number of chunks."""
    return (
        bool(metadata.get("sha256"))
        and metadata.get("indexed_fingerprint") == fingerprint
        and storedCount > 0
        and metadata.get("indexed_chunk_count") == storedCount
    )


def markIndexed(
    session: requests.Session, supabaseUrl: str, documentId: str, fingerprint: str, count: int
) -> None:
    """Save both fields together after all chunk writes have succeeded."""
    rows = updateTableFields(
        session, supabaseUrl, "documents", "id", documentId,
        {"indexed_fingerprint": fingerprint, "indexed_chunk_count": count},
        columns="id",
    )
    if len(rows) != 1:
        raise RuntimeError("Processing state was not saved")


def updateChunks(
    supabaseUrl: str,
    supabaseApiKey: str,
    gatewayKey: str | None = None,
    *,
    force: bool = False,
) -> dict[str, Any]:
    """Process new and changed documents and remove inactive chunks."""
    session = startSession(supabaseApiKey, headers={"apikey": supabaseApiKey})
    embeddingClient = createOpenAIClient(apiKey=gatewayKey)
    documents = loadActiveDocuments(session, supabaseUrl)
    stored = loadStoredChunks(session, supabaseUrl)
    storedCounts = Counter(row["document_id"] for row in stored.values())
    statuses = loadDocumentStatuses(session, supabaseUrl)
    chunkReport = removeInactiveChunks(session, supabaseUrl, statuses, storedCounts)
    report = {
        "documents_processed": 0,
        "documents_indexed": 0,
        "documents_skipped": 0,
        "documents_unsupported": 0,
        "documents_processing_failed": 0,
        "chunks": chunkReport,
    }

    converter = None
    for metadata in documents:
        documentId = metadata["id"]
        if statuses.get(documentId) != ACTIVE:
            continue
        if metadata.get("doc_type") not in SUPPORTED_DOC_TYPES:
            report["documents_unsupported"] += 1
            continue

        fingerprint = documentFingerprint(metadata)
        if not force and isIndexed(metadata, fingerprint, storedCounts[documentId]):
            report["documents_skipped"] += 1
            print(f"{documentId}: unchanged, skipped")
            continue

        try:
            pdf = downloadPdf(session, supabaseUrl, documentId)
            if metadata.get("sha256") and hashlib.sha256(pdf).hexdigest() != metadata["sha256"]:
                raise ValueError("PDF hash does not match metadata")

            if converter is None:
                converter = create_converter()
            document = DownloadedDocument(metadata=metadata, pdf_bytes=pdf)
            parsed = parseDocument(document, converter=converter)
            chunks = chunkDocument(parsed)
            if not chunks:
                raise ValueError("No chunks generated")
            report["documents_processed"] += 1
        except Exception as error:
            report["documents_processing_failed"] += 1
            print(f"ERROR: could not process {documentId}: {error}")
            continue

        try:
            result = updateDocument(session, supabaseUrl, embeddingClient, documentId, chunks, stored)
            recordChunkUpdate(chunkReport, documentId, result)
        except Exception as error:
            chunkReport["documents_failed"] += 1
            print(f"ERROR: could not update {documentId}: {error}")
            continue

        try:
            markIndexed(session, supabaseUrl, documentId, fingerprint, len(chunks))
            report["documents_indexed"] += 1
            print(f"{documentId}: fingerprint saved", flush=True)
        except Exception as error:
            report["documents_processing_failed"] += 1
            print(f"ERROR: could not mark {documentId}: {error}")

    if report["documents_processing_failed"] or chunkReport["documents_failed"]:
        print(json.dumps(report, indent=2))
        raise RuntimeError("Document or chunk update failed")
    return report


def main(argv: list[str] | None = None) -> int:
    """Run the in-memory chunk update from environment variables."""

    parser = argparse.ArgumentParser(description="Update document chunks.")
    parser.add_argument("--force", action="store_true",
                        help="Reprocess all active supported documents.")
    args = parser.parse_args(argv)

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
            force=args.force,
        )
    except Exception as error:
        print(f"In-memory chunk update failed: {error}")
        return 1

    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
