"""Tests for body_elements: text, page numbers and positions taken from Docling items."""
from docling_core.types.doc import BoundingBox, CoordOrigin, DocItemLabel, DoclingDocument, ProvenanceItem

from compliance_search.ingestion.parsing.elements import body_elements


def position(page, top):
    box = BoundingBox(l=50, t=top, r=500, b=top - 10, coord_origin=CoordOrigin.BOTTOMLEFT)
    return ProvenanceItem(page_no=page, bbox=box, charspan=(0, 5))


def test_heading_keeps_its_page_position_and_level():
    doc = DoclingDocument(name="regulation")
    doc.add_heading("Article 1", level=2, prov=position(page=3, top=700))

    [element] = body_elements(doc)

    assert element == {
        "label": "section_header", "text": "Article 1", "level": 2, "page": 3, "pages": [3],
        "bbox": {"l": 50.0, "t": 700.0, "r": 500.0, "b": 690.0, "coord_origin": "BOTTOMLEFT"},
    }


def test_text_across_two_pages_keeps_both_pages():
    doc = DoclingDocument(name="regulation")
    item = doc.add_text(DocItemLabel.TEXT, "Split text", prov=position(page=3, top=100))
    item.prov.append(position(page=4, top=780))

    [element] = body_elements(doc)

    assert (element["page"], element["pages"]) == (3, [3, 4])
    assert [(box["page"], box["bbox"]["t"]) for box in element["prov"]] == [(3, 100.0), (4, 780.0)]


def test_list_item_keeps_its_marker():
    doc = DoclingDocument(name="regulation")
    doc.add_list_item("First point", enumerated=True, marker="(a)", parent=doc.add_list_group())

    [element] = body_elements(doc)

    assert (element["text"], element["marker"], element["enumerated"]) == ("First point", "(a)", True)
