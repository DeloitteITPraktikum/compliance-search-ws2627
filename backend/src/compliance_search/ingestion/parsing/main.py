"""Parse PDFs with Docling: PDF -> elements in reading order.

The nightly sync calls parseDocument for each PDF that needs indexing.
Run by hand, main() reads out/pdfs/<doc_type>/<id>.pdf (written by
ingestion/downloading/download.py) and writes
out/parsed/docling/<doc_type>/<id>/elements.jsonl, which chunking/main.py reads:

    uv run --project backend python -m compliance_search.ingestion.parsing.main
"""
import json
import time
from collections.abc import Iterable
from pathlib import Path

from docling.document_converter import DocumentConverter

from compliance_search.ingestion.local_output import PARSED_FOLDER, PDF_FOLDER, REPOSITORY_ROOT
from compliance_search.ingestion.models.documents import DownloadedDocument, ParsedDocument
from compliance_search.ingestion.parsing.parser import create_converter, parse_pdf, parse_pdf_bytes
from compliance_search.ingestion.run_report import (
    RunStats,
    print_document,
    print_failure,
    print_start,
    print_summary,
)

# The doc types the Docling chunker (chunking/chunker.py) supports
SOURCE_DOC_TYPES = [
    "regulation", "delegated_regulation", "implementing_regulation", "consolidated", "guideline", "circular",
]

SOURCE_ROOT = PDF_FOLDER
OUTPUT_FOLDER = PARSED_FOLDER / "docling"  # <doc_type>/<id>/elements.jsonl


def elements_path(doc_type: str, document_id: str) -> Path:
    """Where main() writes the elements of a document and chunking/main.py reads them."""
    return OUTPUT_FOLDER / doc_type / document_id / "elements.jsonl"


def write_elements(elements: list[dict], out_path: Path) -> None:
    """Write the elements to out_path, one JSON object per line."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        for el in elements:
            f.write(json.dumps(el, ensure_ascii=False) + "\n")


def parseDocument(document: DownloadedDocument, *, converter: DocumentConverter | None = None) -> ParsedDocument:
    """Parse a downloaded document completely in memory."""
    elements = parse_pdf_bytes(document.pdf_bytes, converter=converter)
    if not elements:
        raise ValueError("Docling found no text")
    return ParsedDocument(metadata=document.metadata, elements=elements)


def parseDocuments(documents: Iterable[DownloadedDocument]) -> Iterable[ParsedDocument]:
    """Parse downloaded documents and yield the parsed results; a failing document is reported and skipped."""
    converter = create_converter()
    for document in documents:
        try:
            yield parseDocument(document, converter=converter)
        except Exception as error:  # noqa: BLE001 - report the document and go on with the next one
            documentId = document.metadata.get("id", "<unknown>")
            print(f"ERROR: could not parse {documentId}: {error}")


def main() -> None:
    pdf_files = sorted(
        pdf_path
        for doc_type in SOURCE_DOC_TYPES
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
            elements = parse_pdf(pdf_path, converter=converter)
            if not elements:
                raise ValueError("Docling found no text")
            write_elements(elements, output)
            print_document(run, number, document_id, elements, start)
        except Exception as exc:  # noqa: BLE001 - report the document and go on with the next one
            print_failure(run, number, document_id, exc)
            # Delete the output of an earlier run, so chunking does not use stale elements
            output.unlink(missing_ok=True)

    print_summary(run)


if __name__ == "__main__":
    main()
