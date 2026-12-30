"""Incrementally update searchable chunks in Supabase from active documents.

The nightly sync processes changed PDFs in memory. Running this module on its
own skips the document sync and writes to the live Supabase chunks table.
"""
import argparse
import hashlib
import json
import sys
from collections import Counter
from typing import Any

import requests

from compliance_search.clients.clients_config import (
    load_database_api_settings,
    load_document_api_settings,
)
from compliance_search.clients.openai.general_openai_api import create_openai_client
from compliance_search.clients.rest.database_api import (
    create_database_session,
    download_pdf,
    update_table_fields,
)
from compliance_search.ingestion.chunking import chunks as chunking
from compliance_search.ingestion.chunking.chunk_documents import chunk_document, chunk_documents
from compliance_search.ingestion.downloading.download import (
    DOCUMENTS_TABLE,
    SUPPORTED_DOC_TYPES,
    load_active_documents,
)
from compliance_search.ingestion.indexing.store_chunks import (
    ACTIVE,
    load_document_statuses,
    load_stored_chunks,
    remove_deleted_chunks,
    update_all_chunks,
    update_document,
)
from compliance_search.ingestion.models.documents import DownloadedDocument
from compliance_search.ingestion.parsing.parse_documents import parse_document, parse_documents
from compliance_search.ingestion.parsing.parser import create_converter
from compliance_search.ingestion.run_report import record_failure


def document_fingerprint(metadata: dict[str, Any]) -> str:
    """Identify the PDF, its version date and the chunker that produced the chunks.

    version_date is included because citations use it as the version. Status is
    left out because search reads it from the documents table.
    """
    fields = ("sha256", "version_date")
    payload = {
        "metadata": {key: metadata.get(key) for key in fields},
        "chunker_version": chunking.CHUNKER_VERSION,
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def is_indexed(metadata: dict[str, Any], fingerprint: str, stored_count: int) -> bool:
    """Only skip a verified PDF when its fingerprint and stored chunk count agree."""
    return (
        bool(metadata.get("sha256"))
        and metadata.get("indexed_fingerprint") == fingerprint
        and stored_count > 0
        and metadata.get("indexed_chunk_count") == stored_count
    )


def mark_indexed(
    session: requests.Session, supabase_url: str, document_id: str, fingerprint: str, count: int,
) -> None:
    """Save both indexing fields together, after every chunk write succeeds."""
    rows = update_table_fields(
        session,
        supabase_url,
        DOCUMENTS_TABLE,
        "id",
        document_id,
        {"indexed_fingerprint": fingerprint, "indexed_chunk_count": count},
        columns="id",
    )
    if len(rows) != 1:
        raise RuntimeError("Processing state was not saved")


def _download_documents(
    documents: list[dict[str, Any]],
    session: requests.Session,
    supabase_url: str,
    failures: Counter[str],
):
    """Yield supported PDFs from an already-loaded active-document list."""
    for metadata in documents:
        document_type = metadata.get("doc_type")
        document_id = metadata.get("id", "<unknown>")
        if document_type not in SUPPORTED_DOC_TYPES:
            print(f"WARNING: skipping unsupported document type {document_type} for {document_id}")
            continue
        try:
            yield DownloadedDocument(
                metadata=metadata,
                pdf_bytes=download_pdf(session, supabase_url, document_id),
            )
        except Exception as error:
            record_failure(failures, "download", document_id, error)


def _update_without_fingerprints(
    session: requests.Session,
    supabase_url: str,
    embedding_client: Any,
    documents: list[dict[str, Any]],
) -> dict[str, dict[str, int]]:
    """Keep processing legacy document rows that do not yet include a PDF hash."""
    failures: Counter[str] = Counter()
    downloaded = _download_documents(documents, session, supabase_url, failures)
    parsed = parse_documents(downloaded, failures)
    chunks = chunk_documents(parsed, failures)
    report = update_all_chunks(session, supabase_url, embedding_client, chunks)
    failures["index"] = report["documents_failed"]
    total = failures.total()
    if total:
        summary = ", ".join(f"{stage}={count}" for stage, count in failures.items() if count)
        noun = "document" if total == 1 else "documents"
        raise RuntimeError(f"Chunk update failed for {total} {noun} ({summary}).")
    return {"chunks": report}


def update_chunks(
    supabaseUrl: str,
    supabaseApiKey: str,
    gatewayKey: str | None = None,
    *,
    force: bool = False,
) -> dict[str, Any]:
    """Process changed documents and remove chunks for deleted documents."""
    session = create_database_session(supabaseApiKey)
    embedding_client = create_openai_client(apiKey=gatewayKey)
    documents = load_active_documents(session, supabaseUrl)

    if not any(document.get("sha256") for document in documents) and not any(
        "indexed_fingerprint" in document or "indexed_chunk_count" in document
        for document in documents
    ):
        return _update_without_fingerprints(
            session, supabaseUrl, embedding_client, documents
        )

    stored = load_stored_chunks(session, supabaseUrl)
    stored_counts = Counter(row["document_id"] for row in stored.values())
    statuses = load_document_statuses(session, supabaseUrl)
    chunk_report = remove_deleted_chunks(session, supabaseUrl, statuses, stored_counts)
    report: dict[str, Any] = {
        "documents_processed": 0,
        "documents_indexed": 0,
        "documents_skipped": 0,
        "documents_unsupported": 0,
        "documents_processing_failed": 0,
        "chunks": chunk_report,
    }

    converter = None
    for metadata in documents:
        document_id = metadata["id"]
        if statuses.get(document_id) != ACTIVE:
            continue
        if metadata.get("doc_type") not in SUPPORTED_DOC_TYPES:
            report["documents_unsupported"] += 1
            continue

        fingerprint = document_fingerprint(metadata)
        if not force and is_indexed(metadata, fingerprint, stored_counts[document_id]):
            report["documents_skipped"] += 1
            print(f"{document_id}: unchanged, skipped")
            continue

        try:
            pdf_bytes = download_pdf(session, supabaseUrl, document_id)
            if metadata.get("sha256") and hashlib.sha256(pdf_bytes).hexdigest() != metadata["sha256"]:
                raise ValueError("PDF hash does not match metadata")

            if converter is None:
                converter = create_converter()
            document = DownloadedDocument(metadata=metadata, pdf_bytes=pdf_bytes)
            parsed = parse_document(document, converter=converter)
            chunks = chunk_document(parsed)
            if not chunks:
                raise ValueError("No chunks generated")
            report["documents_processed"] += 1
        except Exception as error:
            report["documents_processing_failed"] += 1
            print(f"ERROR: could not process {document_id}: {error}")
            continue

        try:
            result = update_document(
                session, supabaseUrl, embedding_client, document_id, chunks, stored
            )
            if result["stored"] or result["removed"]:
                chunk_report["documents_updated"] += 1
                chunk_report["chunks_stored"] += result["stored"]
                chunk_report["chunks_removed"] += result["removed"]
                print(f"{document_id}: stored {result['stored']}, removed {result['removed']} chunks")
            else:
                chunk_report["documents_unchanged"] += 1
        except Exception as error:
            chunk_report["documents_failed"] += 1
            print(f"ERROR: could not update {document_id}: {error}")
            continue

        try:
            mark_indexed(session, supabaseUrl, document_id, fingerprint, len(chunks))
            report["documents_indexed"] += 1
            print(f"{document_id}: fingerprint saved", flush=True)
        except Exception as error:
            report["documents_processing_failed"] += 1
            print(f"ERROR: could not mark {document_id}: {error}")

    if report["documents_processing_failed"] or chunk_report["documents_failed"]:
        print(json.dumps(report, indent=2))
        raise RuntimeError("Document or chunk update failed")
    return report


def main(argv: list[str] | None = None) -> int:
    """Run the in-memory chunk update using backend settings and environment credentials."""
    parser = argparse.ArgumentParser(description="Update document chunks.")
    parser.add_argument(
        "--force", action="store_true", help="Reprocess all active supported documents."
    )
    args = parser.parse_args(argv)

    database_settings = load_database_api_settings()
    document_settings = load_document_api_settings()
    supabase_url = database_settings.supabaseUrl
    supabase_api_key = database_settings.supabaseApiKey
    gateway_key = document_settings.gatewayKey
    if not supabase_api_key:
        print("SUPABASE_API_KEY is missing. Add it to setup/.env.")
        return 1

    try:
        report = update_chunks(
            supabaseUrl=supabase_url,
            supabaseApiKey=supabase_api_key,
            gatewayKey=gateway_key,
            force=args.force,
        )
    except Exception as error:
        print(f"In-memory chunk update failed: {error}")
        return 1

    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
