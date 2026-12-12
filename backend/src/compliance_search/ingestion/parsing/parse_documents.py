"""Parse PDFs with Docling into elements in reading order.

The nightly pipeline reads PDF bytes. The local command reads files from
out/pdfs/<doc_type>/<id>.pdf and writes
out/parsed/docling/<doc_type>/<id>/elements.jsonl for the chunking command:

    uv run --project backend python -m compliance_search.ingestion.parsing.parse_documents
"""
import hashlib
import json
import time
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

from docling.document_converter import DocumentConverter

from compliance_search.ingestion.local_output import PARSED_FOLDER, PDF_FOLDER, REPOSITORY_ROOT, SOURCE_HASH_FILE
from compliance_search.ingestion.models.document_types import SUPPORTED_DOC_TYPES
from compliance_search.ingestion.models.documents import DownloadedDocument, ParsedDocument
from compliance_search.ingestion.parsing.parser import create_converter, parse_pdf, parse_pdf_bytes
from compliance_search.ingestion.run_report import (
    RunStats,
    print_document,
    print_failure,
    print_start,
    print_summary,
    record_failure,
)


def parse_documents(
    documents: Iterable[DownloadedDocument], failures: Counter[str] | None = None,
) -> Iterable[ParsedDocument]:
    """Yield parsed documents, logging and skipping failed PDFs."""
    converter = create_converter()
    for document in documents:
        try:
            yield parse_document(document, converter=converter)
        except Exception as error:  # noqa: BLE001 - report the document and go on with the next one
            record_failure(failures, "parse", document.metadata.get("id", "<unknown>"), error)


def parse_document(
    document: DownloadedDocument, *, converter: DocumentConverter | None = None,
) -> ParsedDocument:
    """Parse the downloaded bytes and keep the document metadata."""
    elements = parse_pdf_bytes(document.pdf_bytes, converter=converter)
    if not elements:
        raise ValueError("Docling found no text")
    return ParsedDocument(metadata=document.metadata, elements=elements)


# Local command: write one elements.jsonl per PDF.

SOURCE_ROOT = PDF_FOLDER
OUTPUT_FOLDER = PARSED_FOLDER / "docling"  # <doc_type>/<id>/elements.jsonl


def elements_path(doc_type: str, document_id: str) -> Path:
    """Where main() writes the elements of a document and chunking/chunk_documents.py reads them."""
    return OUTPUT_FOLDER / doc_type / document_id / "elements.jsonl"


def write_elements(elements: list[dict], out_path: Path, pdf_hash: str) -> None:
    """Mark the cache reusable only after all elements have been written."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    source_hash = out_path.with_name(SOURCE_HASH_FILE)
    source_hash.unlink(missing_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        for el in elements:
            f.write(json.dumps(el, ensure_ascii=False) + "\n")
    source_hash.write_text(pdf_hash, encoding="ascii")


def main() -> None:
    pdf_files = sorted(
        pdf_path
        for doc_type in SUPPORTED_DOC_TYPES
        for pdf_path in (SOURCE_ROOT / doc_type).rglob("*.pdf")
    )
    print_start(pdf_files, SOURCE_ROOT, OUTPUT_FOLDER, REPOSITORY_ROOT)

    run = RunStats(total=len(pdf_files))
    converter = create_converter()
    for number, pdf_path in enumerate(pdf_files, start=1):
        document_id = pdf_path.stem
        doc_type = pdf_path.relative_to(SOURCE_ROOT).parts[0]
        output = elements_path(doc_type, document_id)
        start = time.perf_counter()
        try:
            with pdf_path.open("rb") as pdf:
                pdf_hash = hashlib.file_digest(pdf, "sha256").hexdigest()
            elements = parse_pdf(pdf_path, converter=converter)
            write_elements(elements, output, pdf_hash)
            print_document(run, number, document_id, elements, start)
        except Exception as exc:  # noqa: BLE001 - report the document and go on with the next one
            print_failure(run, number, document_id, exc)
            # Delete the output of an earlier run, so chunking does not use stale elements
            output.unlink(missing_ok=True)
            output.with_name(SOURCE_HASH_FILE).unlink(missing_ok=True)

    print_summary(run)


if __name__ == "__main__":
    main()
