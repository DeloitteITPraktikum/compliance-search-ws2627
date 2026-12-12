"""Parse one PDF (EU regulation, EBA guideline, BaFin circular) into elements in reading order.

Works for every doc type of the Docling chunker (regulation,
delegated_regulation, implementing_regulation, consolidated, guideline,
circular): nothing here depends on the doc type.

parse_pdf runs four steps:

    1. turn sideways pages upright       derotate.py
    1b. remove Acrobat watermarks        watermarks.py
    2. let Docling read the layout       docling_settings.py
    3. turn Docling items into elements  elements.py
       + rescue headings that Docling    headings.py (repair 1)
         took for a page header
    4. give letter-spaced headings       headings.py (repair 2)
       their word gaps back

What an element looks like is described in elements.py. Docling (MIT) reads
the layout, pypdf (BSD) is used for steps 1, 1b and 4.
"""
import tempfile
from pathlib import Path

from docling.datamodel.base_models import InputFormat
from docling.document_converter import DocumentConverter, PdfFormatOption
from pypdf import PdfReader

from compliance_search.ingestion.parsing.derotate import derotated_copy, find_sideways_pages
from compliance_search.ingestion.parsing.docling_settings import DoclingSettings
from compliance_search.ingestion.parsing.elements import body_elements
from compliance_search.ingestion.parsing.headings import (
    insert_rescued,
    rescued_headings,
    respace_letter_spaced,
)
from compliance_search.ingestion.parsing.watermarks import find_watermarked_pages, watermark_free_copy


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
        # 1. Turn sideways pages upright
        rotations = find_sideways_pages(PdfReader(pdf_path)) if derotate else {}
        source = derotated_copy(pdf_path, rotations, Path(tmp)) if rotations else pdf_path

        # 1b. Remove watermarks that Docling would read as text
        watermarks = find_watermarked_pages(PdfReader(source))
        source = watermark_free_copy(source, watermarks, Path(tmp)) if watermarks else source

        # 2. Let Docling read the layout
        doc = converter.convert(source).document

        # 3. Every body item in reading order, plus the rescued headings, numbered
        elements = insert_rescued(body_elements(doc), rescued_headings(doc))
        elements = [{"index": index, **element} for index, element in enumerate(elements)]

        # 4. Letter-spaced headings get their word gaps back
        return respace_letter_spaced(elements, source)


def parse_pdf_bytes(
    pdf_bytes: bytes, *, derotate: bool = True, converter: DocumentConverter | None = None
) -> list[dict]:
    """Parse a PDF held in memory (nightly sync): write it to a temporary file and call parse_pdf."""
    with tempfile.TemporaryDirectory() as tmp:
        pdf_path = Path(tmp) / "document.pdf"
        pdf_path.write_bytes(pdf_bytes)
        return parse_pdf(pdf_path, derotate=derotate, converter=converter)
