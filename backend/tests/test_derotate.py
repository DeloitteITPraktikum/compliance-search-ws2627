"""Tests for find_sideways_pages: which pages are turned upright before Docling reads them."""
from types import SimpleNamespace
from unittest.mock import Mock

from compliance_search.ingestion.parsing.derotate import find_sideways_pages

UPRIGHT, UP, DOWN = [1, 0, 0, 1, 0, 0], [0, 1, -1, 0, 0, 0], [0, -1, 1, 0, 0, 0]


def make_page(text_matrix, rotation=0):
    page = Mock(rotation=rotation)
    page.extract_text.side_effect = lambda visitor_text: visitor_text("x" * 60, UPRIGHT, text_matrix, None, 10)
    return page


def test_only_sideways_pages_without_a_rotation_are_turned():
    reader = SimpleNamespace(pages=[make_page(UPRIGHT), make_page(UP), make_page(DOWN), make_page(UP, rotation=90)])

    assert find_sideways_pages(reader) == {2: 90, 3: 270}
