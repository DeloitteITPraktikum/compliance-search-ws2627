"""Verify that tracing explains the same chunks produced during ingestion."""

import re
from copy import deepcopy
from pathlib import Path

from compliance_search.ingestion.chunking import chunker, decisions
from compliance_search.ingestion.chunking.chunker import trace_elements

METADATA = {"id": "32024R2956_EN", "family_id": "32024R2956", "version_date": "2024-11-29", "language": "EN",
            "doc_type": "implementing_regulation", "title": "Implementing Regulation (EU) 2024/2956"}
HEADER = ["Column Code", "Column Name", "Type", "Fill-in Instruction", "Fill-in Option"]


def element(text, label="text", page=1, marker=None):
    result = {"label": label, "page": page, "pages": [page], "text": text}
    if marker is not None:
        result["marker"] = marker
    return result


def table(rows, page):
    return {"label": "table", "page": page, "pages": [page], "text": "", "rows": rows}


def document(*recitals, annexes=()):
    """A minimal English implementing regulation: the given recitals, one article, then the given annex elements."""
    return [element("COMMISSION IMPLEMENTING REGULATION (EU) 2024/2956", "section_header"),
            element("THE EUROPEAN COMMISSION,"), element("Whereas:"), *recitals,
            element("HAS ADOPTED THIS REGULATION:"),
            element("Article 1", "section_header"), element("Scope", "section_header"), element("It applies."),
            element("This Regulation shall be binding in its entirety and directly applicable in all Member States."),
            *annexes]


def test_ingestion_skips_trace_collection(monkeypatch):
    def unexpected_trace(*args, **kwargs):
        raise AssertionError("Ingestion should not record decisions or build trace rows")

    monkeypatch.setattr(chunker, "recording", unexpected_trace)
    monkeypatch.setattr(chunker, "ElementTrace", unexpected_trace)

    [article] = chunker.chunk_elements(document(), METADATA)
    assert article.label == "Article 1"


def test_ingestion_and_verification_agree_on_split_chunks_without_changing_input():
    recital = element("A long recital. " * 25, "list_item", marker="(1)")
    elements = document(recital)
    original = deepcopy(elements)

    chunks = chunker.chunk_elements(elements, METADATA, max_chars=150)
    trace = trace_elements(elements, METADATA, max_chars=150)

    assert elements == original
    assert chunks == trace.chunks
    row = trace.elements[elements.index(recital)]
    assert "block_cut" in row.decisions
    assert len(row.chunk_ids) > 1
    assert row.chunk_ids == [chunk.chunk_id for chunk in chunks if chunk.unit_type == "recital"]


# Does every chunk come from at least one element (no block forgot where it came from)?
def test_every_chunk_has_an_element():
    markdown_table = table([["Field", "Meaning"], ["Name", "The legal name"]], 10)
    elements = document(element("It is necessary.", "list_item", marker="(1)"),
                        annexes=[element("ANNEX I", "section_header", 10), element("The institution reports."),
                                 markdown_table])

    trace = trace_elements(elements, METADATA)

    traced = {chunk_id for row in trace.elements for chunk_id in row.chunk_ids}
    assert {chunk.chunk_id for chunk in trace.chunks} == traced


# Is a page footer dropped, with its reason?
def test_page_footer_is_dropped():
    footer = element("EN", "page_footer")
    elements = document(footer)

    row = trace_elements(elements, METADATA).elements[elements.index(footer)]

    assert (row.section, row.drop_reason) == ("recitals", "page footer")


# Does a recital paragraph lead to its unit and chunk?
def test_recital_leads_to_its_unit_and_chunk():
    recital = element("It is necessary.", "list_item", marker="(1)")
    elements = document(recital)

    row = trace_elements(elements, METADATA).elements[elements.index(recital)]

    assert (row.section, row.drop_reason, row.unit_keys, row.chunk_ids) == (
        "recitals", None, ["recital#001"], ["32024R2956_EN#recital#001#part-001"])


# Does a column row that runs on across a page break lead to its column unit from both table elements?
def test_column_row_over_page_break():
    first = table([HEADER, ["B_01.01.0040", "Type", "Closed set of options", "1. credit institutions;", "Mandatory"]],
                  10)
    second = table([HEADER, ["", "", "", "2. payment institutions;", ""]], 11)
    elements = document(annexes=[element("ANNEX I", "section_header", 10), first, second])

    rows = trace_elements(elements, METADATA).elements

    assert rows[elements.index(first)].unit_keys == ["annex#B_01.01.0040"]
    assert rows[elements.index(second)].unit_keys == ["annex#B_01.01.0040"]


# Is the annex page without an "ANNEX" heading marked with the decision that put it into the annexes?
def test_implicit_annex_is_marked():
    annex_text = element("Template 1: the reporting entity.", page=2)
    elements = document(annexes=[annex_text])

    row = trace_elements(elements, METADATA).elements[elements.index(annex_text)]

    assert row.section == "annex"
    assert "implicit_annex" in row.decisions


# Is every decision the code notes explained in decisions.py (also those no test document triggers)?
def test_every_noted_decision_is_explained():
    source = "".join(path.read_text() for path in Path(decisions.__file__).parent.rglob("*.py"))
    noted = set(re.findall(r'\bnote\(.*, "([a-z_]+)"\)', source))  # note(element, "implicit_annex")

    assert noted and noted <= set(decisions.DECISIONS)
