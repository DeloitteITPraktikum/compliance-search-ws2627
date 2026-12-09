"""Parse PDFs with Docling by hand: PDF -> elements in reading order.

Reads every PDF in out/pdfs/<doc_type>/<id>.pdf (written by
ingestion/downloading/download.py, or put there by hand) and writes
out/parsed/docling/<doc_type>/<id>/elements.jsonl, one element per line
(see elements.py):

    uv run --project backend python -m compliance_search.ingestion.parsing.docling.main

The nightly sync does not use this parser yet: it still runs the line-based
parser in parsing/, because the chunker cannot read elements yet.
"""
import json
import time
from pathlib import Path

from compliance_search.ingestion.local_output import PARSED_FOLDER, PDF_FOLDER, REPOSITORY_ROOT
from compliance_search.ingestion.parsing.docling.parser import parse_pdf
from compliance_search.ingestion.run_report import (
    RunStats,
    print_elements,
    print_failure,
    print_start,
    print_summary,
)

SOURCE_ROOT = PDF_FOLDER
OUTPUT_FOLDER = PARSED_FOLDER / "docling"  # <doc_type>/<id>/elements.jsonl


def elements_path(doc_type: str, document_id: str) -> Path:
    """Where main() writes the elements of a document."""
    return OUTPUT_FOLDER / doc_type / document_id / "elements.jsonl"


def write_elements(elements: list[dict], out_path: Path) -> None:
    """Write the elements to out_path, one JSON object per line."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        for el in elements:
            f.write(json.dumps(el, ensure_ascii=False) + "\n")


def main() -> None:
    # Nothing in the parser depends on the doc type, so every PDF is parsed
    pdf_files = sorted(SOURCE_ROOT.rglob("*.pdf"))
    print_start(pdf_files, SOURCE_ROOT, OUTPUT_FOLDER, REPOSITORY_ROOT)

    run = RunStats(total=len(pdf_files))
    for number, pdf_path in enumerate(pdf_files, start=1):
        document_id = pdf_path.stem
        doc_type = pdf_path.relative_to(SOURCE_ROOT).parts[0]
        output = elements_path(doc_type, document_id)
        start = time.perf_counter()
        try:
            elements = parse_pdf(pdf_path)
            if not elements:
                raise ValueError("Docling found no text")
            write_elements(elements, output)
            print_elements(run, number, document_id, elements, start)
        except Exception as exc:  # noqa: BLE001 - report the document and go on with the next one
            print_failure(run, number, document_id, exc)
            # Delete the output of an earlier run, so nothing reads stale elements
            output.unlink(missing_ok=True)

    print_summary(run)


if __name__ == "__main__":
    main()
