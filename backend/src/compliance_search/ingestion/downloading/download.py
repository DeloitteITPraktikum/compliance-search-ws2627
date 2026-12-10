"""Download the active documents from Supabase for parsing and chunking (DEL-102).

Since DEL-98 the nightly sync stores the PDFs and their metadata only in
Supabase (Storage bucket ``documents`` and table ``documents``). There are two
ways to get them back:

- fetchActiveDocuments yields each active document with its PDF bytes and
  writes nothing to disk. The nightly sync uses it through
  ingestion/sync/update_chunks.py. It skips doc types the parser does not
  support yet (SUPPORTED_DOC_TYPES).
- saveDocumentsLocally, also run by this script, writes local files so that
  parsing/main.py and chunking/main.py can be run by hand, e.g. to inspect
  their output:

      out/pdfs/<doc_type>/<id>.pdf   the PDF from Supabase Storage
      out/metadata/<id>.json         the row from the table documents

  PDFs of documents that are no longer active are removed from out/pdfs/,
  so they are not parsed again. The folders are set in ingestion/local_output.py.

    uv run --env-file setup/.env --project backend python backend/src/compliance_search/ingestion/downloading/download.py

Needs SUPABASE_URL and SUPABASE_API_KEY.
"""
import hashlib
import json
import sys
from pathlib import Path
from collections.abc import Iterable
from typing import Any
from dataclasses import dataclass
import requests
from compliance_search.ingestion.models.documents import DownloadedDocument
from compliance_search.clients.rest.database_api import downloadPdf, searchTableRows
from compliance_search.clients.rest.general_rest_api import startSession
from compliance_search.clients.clients_config import loadDatabaseApiSettings
from compliance_search.ingestion.local_output import METADATA_FOLDER, PDF_FOLDER

DOCUMENTS_TABLE = "documents"
PAGE_SIZE = 1000  # Supabase returns at most 1000 rows per request
SUPPORTED_DOC_TYPES = frozenset(
    {
        "regulation",
        "delegated_regulation",
        "implementing_regulation",
        "consolidated",
        "guideline",
        "circular",
    }
)


def loadActiveDocuments(session: requests.Session, supabaseUrl: str) -> list[dict[str, Any]]:
    """Return every row of the table documents whose status is active.

    Args:
        session: Authenticated Supabase session.
        supabaseUrl: Supabase project URL.

    Returns:
        The rows of all active documents.
    """
    documents: list[dict[str, Any]] = []
    offset = 0
    while True:
        rows = searchTableRows(
            session,
            supabaseUrl,
            DOCUMENTS_TABLE,
            {"status": "eq.active"},
            limit=PAGE_SIZE,
            offset=offset,
        )
        documents.extend(rows)
        if len(rows) < PAGE_SIZE:
            return documents
        offset += PAGE_SIZE


def pdfPath(document: dict[str, Any]) -> Path:
    """Return where the parser expects the PDF: out/pdfs/<doc_type>/<id>.pdf."""
    return PDF_FOLDER / document["doc_type"] / f"{document['id']}.pdf"


def isUpToDate(path: Path, sha256: str | None) -> bool:
    """Return True if the local PDF exists and has the expected hash."""
    if not sha256 or not path.exists():
        return False
    return hashlib.sha256(path.read_bytes()).hexdigest() == sha256


def removeInactivePdfs(activeIds: set[str]) -> list[str]:
    """Delete local PDFs in out/pdfs/ whose document is no longer active.

    Args:
        activeIds: IDs of all active documents.

    Returns:
        The IDs of the removed PDFs.
    """
    removed = []
    for path in PDF_FOLDER.rglob("*.pdf"):
        if path.stem not in activeIds:
            path.unlink()
            removed.append(path.stem)
    return removed


def saveDocumentsLocally(session: requests.Session, supabaseUrl: str) -> dict[str, int]:
    """Write the PDF and the metadata of every active document to the local folders.

    Args:
        session: Authenticated Supabase session.
        supabaseUrl: Supabase project URL.

    Returns:
        Counts of downloaded, unchanged, removed and failed documents.
    """
    documents = loadActiveDocuments(session, supabaseUrl)
    removed = removeInactivePdfs({document["id"] for document in documents})

    downloaded = 0
    unchanged = 0
    failed = 0
    METADATA_FOLDER.mkdir(parents=True, exist_ok=True)
    for document in documents:
        path = pdfPath(document)
        try:
            if isUpToDate(path, document.get("sha256")):
                unchanged += 1
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(downloadPdf(session, supabaseUrl, document["id"]))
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


def fetchActiveDocuments(session: requests.Session, supabaseUrl: str) -> Iterable[DownloadedDocument]:
    """Yield every active document of a supported doc type with its PDF bytes, without writing to disk.

    Args:
        session: Authenticated Supabase session.
        supabaseUrl: Supabase project URL.

    Yields:
        DownloadedDocument containing metadata and PDF bytes.
    """
    activeDocuments = loadActiveDocuments(session, supabaseUrl)

    for metadata in activeDocuments:
        documentType = metadata.get("doc_type")
        if documentType not in SUPPORTED_DOC_TYPES:
            print(f"WARNING: skipping unsupported document type {documentType} for {metadata['id']}")
            continue
        try:
            pdfBytes = downloadPdf(session, supabaseUrl, metadata["id"])
            yield DownloadedDocument(metadata=metadata, pdf_bytes=pdfBytes)
        except Exception as error:
            print(f"ERROR: could not download {metadata['id']}: {error}")


def main() -> int:
    settings = loadDatabaseApiSettings()
    supabaseUrl = settings.supabaseUrl
    supabaseKey = settings.supabaseApiKey
    if not supabaseUrl or not supabaseKey:
        print("SUPABASE_URL or SUPABASE_API_KEY is missing. Add both to setup/.env.")
        return 1

    session = startSession(supabaseKey, headers={"apikey": supabaseKey})
    result = saveDocumentsLocally(session, supabaseUrl)
    print(json.dumps(result, indent=2))
    return 1 if result["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
