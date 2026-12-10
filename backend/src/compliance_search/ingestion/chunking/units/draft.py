"""Units and blocks: what step 2 produces and step 3 turns into chunks.

A unit is one citable piece of the document: a recital, an article, an annex
part, one column definition or one EU template (recitals.py, articles.py,
annexes.py). Its text is a list of blocks: paragraphs and table rows. Step 3
(chunking/chunks.py) packs the blocks into chunks and only splits a unit between blocks.

Every block also remembers the positions of the input elements it came from
(Block.elements), so the pipeline trace (chunker.py: trace_elements) can tell
which unit and chunk an element ended in. chunker.py stores the position in
each element under POSITION before step 1.
"""
from dataclasses import dataclass, field

from compliance_search.ingestion.chunking.text.cleaning import paragraph
from compliance_search.models import UnitType

# The key under which chunker.py stores an element's position in the input list.
# For parsed documents it equals the parser's "index"; test elements have no "index".
POSITION = "position"


@dataclass
class Block:
    """One paragraph or table row of a unit. A unit is split only between blocks."""

    text: str
    pages: set[int]
    table_header: str | None = None  # the Markdown header of the table this row belongs to
    # Positions of the input elements this block came from; only for the trace
    elements: set[int] = field(default_factory=set)


@dataclass
class DraftUnit:
    """One citable unit before it is cut into chunks."""

    key: str  # middle of the chunk_id: "recital#001", "annex#B_05.01.0090"
    unit_type: UnitType
    label: str  # "Recital 12", "Article 3", "Annex II", "Template EU OV1"
    title: str | None
    headings: list[str]  # the headings above the unit: "CHAPTER II – …", "ANNEX I – …", "PART 1 – …"
    blocks: list[Block] = field(default_factory=list)


def element_pages(element: dict) -> set[int]:
    """The pages of a Docling element: "pages" if it runs over several, else its "page"."""
    return set(element.get("pages") or [element["page"]])


def element_positions(element: dict) -> set[int]:
    """The position of the element in the input list, as a set; empty if it has none (elements built in tests)."""
    return {element[POSITION]} if POSITION in element else set()


def text_block(element: dict) -> Block:
    """A text or list element as one paragraph block."""
    return Block(paragraph(element), element_pages(element), elements=element_positions(element))
