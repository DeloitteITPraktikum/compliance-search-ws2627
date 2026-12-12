"""Parse one PDF (EU regulation, EBA guideline, BaFin circular) into elements in reading order.

Works for every doc type of the Docling chunker (regulation,
delegated_regulation, implementing_regulation, consolidated, guideline,
circular): nothing here depends on the doc type.

parse_pdf runs four steps:

    1. prepare one corrected PDF         derotate.py and watermarks.py
    2. let Docling read the layout       docling_settings.py
    3. turn Docling items into elements  elements.py
       + rescue headings that Docling    headings.py (repair 1)
         took for a page header
    4. give letter-spaced headings       headings.py (repair 2)
       their word gaps back

What an element looks like is described in elements.py. Docling (MIT) reads
the layout, pypdf (BSD) is used for steps 1 and 4.
"""
import tempfile
from pathlib import Path

from docling.datamodel.base_models import ConversionStatus, InputFormat
from docling.document_converter import DocumentConverter, PdfFormatOption
from pypdf import PdfReader, PdfWriter

from compliance_search.ingestion.parsing.derotate import find_sideways_pages
from compliance_search.ingestion.parsing.docling_settings import DoclingSettings
from compliance_search.ingestion.parsing.elements import body_elements
from compliance_search.ingestion.parsing.headings import (
    insert_rescued,
    rescued_headings,
    respace_letter_spaced,
)
from compliance_search.ingestion.parsing.watermarks import find_watermarked_pages, strip_watermarks


def prepare_pdf(pdf_path: Path, tmp_dir: Path, *, derotate: bool = True) -> Path:
    """Check the original once and write a single corrected copy only when needed."""
    reader = PdfReader(pdf_path)
    rotations = find_sideways_pages(reader) if derotate else {}
    watermarks = find_watermarked_pages(reader)
    if not rotations and not watermarks:
        return pdf_path

    writer = PdfWriter(clone_from=reader)
    for page_number, angle in rotations.items():
        writer.pages[page_number - 1].rotate(angle)
    for page_number, names in watermarks.items():
        strip_watermarks(writer.pages[page_number - 1], names, writer)

    # Keep the original file name for Docling, separate from the input PDF.
    prepared = tmp_dir / "prepared" / pdf_path.name
    prepared.parent.mkdir(parents=True, exist_ok=True)
    writer.write(prepared)
    return prepared


def create_converter(settings: DoclingSettings | None = None) -> DocumentConverter:
    """Create one converter per sequential batch. Docling loads its models on first use."""
    settings = settings or DoclingSettings()
    return DocumentConverter(
        format_options={
            InputFormat.PDF: PdfFormatOption(pipeline_options=settings.pipeline_options())
        }
    )


def parse_pdf(
    pdf_path: Path, settings: DoclingSettings | None = None, derotate: bool = True,
    *, converter: DocumentConverter | None = None,
) -> list[dict]:
    """Convert one PDF using a batch converter or the supplied one-off settings."""
    if converter is None:
        converter = create_converter(settings)
    elif settings is not None:
        raise ValueError("Configure settings when creating the converter.")
    with tempfile.TemporaryDirectory() as tmp:
        source = prepare_pdf(pdf_path, Path(tmp), derotate=derotate)
        result = converter.convert(source)
        # Docling can return partial results without raising. Missing pages must never replace indexed text.
        if result.status != ConversionStatus.SUCCESS:
            detail = f": {result.errors[0].error_message}" if result.errors else ""
            raise ValueError(f"Docling conversion incomplete ({result.status.value}){detail}")

        doc = result.document
        elements = insert_rescued(body_elements(doc), rescued_headings(doc))
        if not elements:
            raise ValueError("Docling found no text")
        elements = [{"index": index, **element} for index, element in enumerate(elements)]

        return respace_letter_spaced(elements, source)


def parse_pdf_bytes(
    pdf_bytes: bytes, *, derotate: bool = True, converter: DocumentConverter | None = None
) -> list[dict]:
    """Parse a PDF held in memory (nightly sync): write it to a temporary file and call parse_pdf."""
    with tempfile.TemporaryDirectory() as tmp:
        pdf_path = Path(tmp) / "document.pdf"
        pdf_path.write_bytes(pdf_bytes)
        return parse_pdf(pdf_path, derotate=derotate, converter=converter)
