"""Load active documents from Supabase Storage and the documents table.

The nightly pipeline downloads supported types in memory. The local command
saves all active PDFs and metadata for inspection under out/.

The nightly sync reads active metadata from the ``documents`` table and fetches
supported PDFs from Supabase Storage. ``fetch_active_documents`` yields every
active, supported PDF for the in-memory workflow.

The local command also saves PDFs and metadata so the parsing and chunking
commands can be run by hand to inspect their output:

    out/pdfs/<doc_type>/<id>.pdf   the PDF from Supabase Storage
    out/metadata/<id>.json         the row from the table documents

PDFs for inactive documents are removed from out/pdfs/. The folders are set in
ingestion/local_output.py.

Needs SUPABASE_API_KEY. The database URL is configured in backend_config.py.
"""
import hashlib
import json
import sys
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import requests

from compliance_search.backend_config import ACTIVE_DOCUMENT_STATUS, DOCUMENTS_TABLE
from compliance_search.clients.clients_config import load_database_api_settings
from compliance_search.clients.rest.database_api import create_database_session, download_pdf, load_all_rows
from compliance_search.ingestion.local_output import METADATA_FOLDER, PDF_FOLDER
from compliance_search.ingestion.models.document_types import SUPPORTED_DOC_TYPES
from compliance_search.ingestion.models.documents import DownloadedDocument
from compliance_search.ingestion.run_report import record_failure

def fetch_active_documents(
    session: requests.Session, supabaseUrl: str, failures: Counter[str] | None = None,
) -> Iterable[DownloadedDocument]:
    """Yield supported documents with PDF bytes, logging and skipping failed downloads."""
    activeDocuments = load_active_documents(session, supabaseUrl)

    for metadata in activeDocuments:
        documentType = metadata.get("doc_type")
        if documentType not in SUPPORTED_DOC_TYPES:
            print(f"WARNING: skipping unsupported document type {documentType} for {metadata['id']}")
            continue
        try:
            pdfBytes = download_pdf(session, supabaseUrl, metadata["id"])
            yield DownloadedDocument(metadata=metadata, pdf_bytes=pdfBytes)
        except Exception as error:
            record_failure(failures, "download", metadata.get("id", "<unknown>"), error)


def load_active_documents(session: requests.Session, supabaseUrl: str) -> list[dict[str, Any]]:
    """Return all active document rows from Supabase."""
    return load_all_rows(
        session,
        supabaseUrl,
        DOCUMENTS_TABLE,
        filters={"status": f"eq.{ACTIVE_DOCUMENT_STATUS}"},
    )


# Local command: save PDFs and metadata under out/.


def pdf_path(document: dict[str, Any]) -> Path:
    """Return where the parser expects the PDF: out/pdfs/<doc_type>/<id>.pdf."""
    return PDF_FOLDER / document["doc_type"] / f"{document['id']}.pdf"


def is_up_to_date(path: Path, sha256: str | None) -> bool:
    """Return True if the local PDF exists and has the expected hash."""
    if not sha256 or not path.exists():
        return False
    return hashlib.sha256(path.read_bytes()).hexdigest() == sha256


def remove_inactive_pdfs(activeIds: set[str]) -> list[str]:
    """Delete PDFs for inactive documents and return their IDs."""
    removed = []
    for path in PDF_FOLDER.rglob("*.pdf"):
        if path.stem not in activeIds:
            path.unlink()
            removed.append(path.stem)
    return removed


def save_documents_locally(session: requests.Session, supabaseUrl: str) -> dict[str, int]:
    """Refresh local metadata and download only PDFs missing or changed on disk."""
    documents = load_active_documents(session, supabaseUrl)
    removed = remove_inactive_pdfs({document["id"] for document in documents})

    downloaded = 0
    unchanged = 0
    failed = 0
    METADATA_FOLDER.mkdir(parents=True, exist_ok=True)
    for document in documents:
        path = pdf_path(document)
        try:
            if is_up_to_date(path, document.get("sha256")):
                unchanged += 1
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(download_pdf(session, supabaseUrl, document["id"]))
                downloaded += 1
            metadataPath = METADATA_FOLDER / f"{document['id']}.json"
            metadataPath.write_text(json.dumps(document, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as error:
            failed += 1
            print(f"ERROR: could not download {document['id']}: {error}")

    return {
        "active": len(documents),
        "downloaded": downloaded,
        "unchanged": unchanged,
        "removed": len(removed),
        "failed": failed,
    }


def main() -> int:
    settings = load_database_api_settings()
    supabaseUrl = settings.supabaseUrl
    supabaseKey = settings.supabaseApiKey
    if not supabaseUrl or not supabaseKey:
        print("SUPABASE_API_KEY is missing. Add it to setup/.env.")
        return 1

    session = create_database_session(supabaseKey)
    result = save_documents_locally(session, supabaseUrl)
    print(json.dumps(result, indent=2))
    return 1 if result["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
