"""Tests for parsing/headings.py: rescued page-header headings and letter-spaced headings."""
import pytest

from compliance_search.ingestion.parsing import headings


# Are the five consolidated grouping levels, an inserted PART and an amendment marker in front all rescued?
@pytest.mark.parametrize("text, rescued", [
    ("PART SEVEN A", True), ("PART ONE", True), ("TEIL 7a", True), ("TITLE Ia", True),
    ("Sub-section 2", True), ("Subsection 1", True), ("Unterabschnitt 3", True), ("SECTION 3", True),
    ("▼M9 CHAPTER IV", True), ("►B ANNEX II", True), ("S e c t i o n 1", True),
    ("02023R1114 — EN — 09.01.2024 — 001.003 — 13", False), ("PART ONE of this Regulation", False),
])
def test_only_structural_headings_are_recognized(text, rescued):
    assert bool(headings.STRUCTURAL_HEADING.match(headings.heading_text(text))) is rescued


def test_rescued_heading_is_placed_above_the_text_of_its_page():
    elements = [{"text": "Article 1", "page": 1, "bbox": {"t": 700.0}},
                {"text": "Annex text", "page": 2, "bbox": {"t": 700.0}},
                {"text": "Next page", "page": 3, "bbox": {"t": 700.0}}]
    heading = {"text": "ANNEX II", "page": 2, "bbox": {"t": 820.0}}

    result = headings.insert_rescued(elements, [heading])

    assert [element["text"] for element in result] == ["Article 1", "ANNEX II", "Annex text", "Next page"]


def test_letter_spaced_headings_get_their_word_gaps_back(fake_page_words):
    fake_page_words[5] = ["▼M17", "Section", "1", "General", "principles", "Article", "111"]
    elements = [{"label": "section_header", "page": 5, "text": "S e c t i o n 1"},
                {"label": "section_header", "page": 5, "text": "G e n e r a l p r i n c i p l e s"},
                {"label": "text", "page": 5, "text": "1 2 3 4 5 6"},
                {"label": "section_header", "page": 5, "text": "N o t o n t h e p a g e"}]

    texts = [element["text"] for element in headings.respace_letter_spaced(elements, "x.pdf")]

    assert texts == ["Section 1", "General principles", "1 2 3 4 5 6", "N o t o n t h e p a g e"]
