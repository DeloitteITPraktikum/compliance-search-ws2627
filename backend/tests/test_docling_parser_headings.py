"""Heading rescue and letter-spacing repair of the Docling parser (parsing/docling/headings.py)."""
import pytest

from compliance_search.ingestion.parsing.docling import headings


# Are the five consolidated grouping levels, an inserted PART and an amendment marker in front all rescued?
@pytest.mark.parametrize("text, rescued", [
    ("PART SEVEN A", True), ("PART ONE", True), ("TEIL 7a", True), ("TITLE Ia", True),
    ("Sub-section 2", True), ("Subsection 1", True), ("Unterabschnitt 3", True), ("SECTION 3", True),
    ("▼M9 CHAPTER IV", True), ("►B ANNEX II", True), ("S e c t i o n 1", True),
    ("02023R1114 — EN — 09.01.2024 — 001.003 — 13", False), ("PART ONE of this Regulation", False),
])
def test_structural_heading(text, rescued):
    assert bool(headings.STRUCTURAL_HEADING.match(headings.heading_text(text))) is rescued


# Does a letter-spaced heading get its word gaps back from the words of the page?
def test_respace_letter_spaced(monkeypatch):
    words = {5: ["▼M17", "Section", "1", "General", "principles", "Article", "111"]}
    monkeypatch.setattr(headings, "PdfReader", lambda path: None)
    monkeypatch.setattr(headings, "layout_words", lambda reader, page: words[page])
    elements = [{"label": "section_header", "page": 5, "text": "S e c t i o n 1"},
                {"label": "section_header", "page": 5, "text": "G e n e r a l p r i n c i p l e s"},
                {"label": "text", "page": 5, "text": "1 2 3 4 5 6"},
                {"label": "section_header", "page": 5, "text": "N o t o n t h e p a g e"}]

    texts = [element["text"] for element in headings.respace_letter_spaced(elements, "x.pdf")]

    assert texts == ["Section 1", "General principles", "1 2 3 4 5 6", "N o t o n t h e p a g e"]
