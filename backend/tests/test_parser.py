"""Tests for parsing/parser.py: from a PDF to numbered elements, with Docling's conversion faked."""
import pytest
from docling_core.types.doc import (
    BoundingBox,
    ContentLayer,
    DocItemLabel,
    DoclingDocument,
    ProvenanceItem,
    TableCell,
    TableData,
)
from pypdf.errors import EmptyFileError

from compliance_search.ingestion.parsing import parser


def position(page, top):
    box = BoundingBox(l=50, t=top, r=500, b=top - 10, coord_origin="BOTTOMLEFT")
    return ProvenanceItem(page_no=page, bbox=box, charspan=(0, 5))


def test_prepare_pdf_reuses_an_unchanged_source(tmp_path, blank_pdf):
    source = tmp_path / "source.pdf"
    source.write_bytes(blank_pdf)

    assert parser.prepare_pdf(source, tmp_path) == source
    assert list(tmp_path.iterdir()) == [source]


def test_parser_returns_repaired_elements_in_order_with_their_pages(fake_docling, fake_page_words, blank_pdf):
    doc = DoclingDocument(name="regulation")
    doc.add_heading("G e n e r a l p r i n c i p l e s", prov=position(page=1, top=700))
    doc.add_text(DocItemLabel.PAGE_HEADER, "ANNEX II", prov=position(page=2, top=820),
                 content_layer=ContentLayer.FURNITURE)
    doc.add_text(DocItemLabel.PAGE_HEADER, "EN L 123", prov=position(page=2, top=830),
                 content_layer=ContentLayer.FURNITURE)
    doc.add_text(DocItemLabel.TEXT, "Annex text", prov=position(page=2, top=700))
    fake_docling.return_value.document = doc
    fake_page_words[1] = ["General", "principles"]

    elements = parser.parse_pdf_bytes(blank_pdf)

    assert [(element["index"], element["page"], element["text"]) for element in elements] == [
        (0, 1, "General principles"), (1, 2, "ANNEX II"), (2, 2, "Annex text"),
    ]


def test_parser_keeps_table_rows_without_exporting_markdown(fake_docling, blank_pdf):
    doc = DoclingDocument(name="table")
    cell = TableCell(text="Scope", start_row_offset_idx=0, end_row_offset_idx=1,
                     start_col_offset_idx=0, end_col_offset_idx=1)
    doc.add_table(data=TableData(num_rows=1, num_cols=1, table_cells=[cell]))
    fake_docling.return_value.document = doc

    [table] = parser.parse_pdf_bytes(blank_pdf)

    assert table["rows"] == [["Scope"]]
    assert "markdown" not in table


def test_document_without_text_is_rejected(fake_docling, blank_pdf):
    fake_docling.return_value.document = DoclingDocument(name="empty")

    with pytest.raises(ValueError, match="no text"):
        parser.parse_pdf_bytes(blank_pdf)


def test_empty_pdf_is_rejected():
    with pytest.raises(EmptyFileError):
        parser.parse_pdf_bytes(b"")
