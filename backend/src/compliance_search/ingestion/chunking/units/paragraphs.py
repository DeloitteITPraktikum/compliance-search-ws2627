"""Step 2d: the numbered sections of an EBA guideline -> one unit per paragraph ("Paragraph 75", key paragraph#075).

The paragraphs of an EBA guideline are numbered through all four sections
("1. Compliance and reporting obligations" to "4. Guidelines on …"), and the
grader cites them by that number (keys.normalize_article: "Paragraph 75" ->
para:75). A paragraph starts at "75.", the Docling list marker or the start
of a list item or text line, if its number is higher than the paragraph
before. Everything up to the next paragraph or heading belongs to it: the
points "a.", "i." with their letters, lines running on after a page break and
tables (the definitions of paragraph 12).

The headings above the paragraphs go into the `headings` of every paragraph
under them, from the top down:

    "4. Guidelines on outsourcing"                        the level-1 section
    → "Title IV - Outsourcing process" / "Titel IV - …"
    → "12 Pre-outsourcing analysis"
    → "12.1 Supervisory conditions for outsourcing"
    → an unnumbered heading ("Definitions", "Status of these guidelines")

A table whose first row is already content (definitions have no header row)
is read row by row: a two-column table as "Term: definition" lines
(definition_table), otherwise as Markdown rows without a header.
"""
import re

from compliance_search.ingestion.chunking.decisions import note
from compliance_search.ingestion.chunking.metadata import MONTHS
from compliance_search.ingestion.chunking.text.cleaning import MERGED_POINTS, clean
from compliance_search.ingestion.chunking.units.articles import group_tables
from compliance_search.ingestion.chunking.units.draft import (
    Block,
    DraftUnit,
    element_pages,
    element_positions,
    text_block,
)
from compliance_search.ingestion.chunking.units.tables import (
    annex_table_rows,
    is_footnote_row,
    markdown_row,
    table_blocks,
    table_cells,
)

# "75." as the Docling list marker
PARAGRAPH_MARKER = re.compile(r"^(\d{1,3})\.$")
# "75. Institutions should …" at the start of the text
PARAGRAPH_IN_TEXT = re.compile(r"^(\d{1,3})\.\s+(?=\S)")
# "31. December 2021" / "30. September 2019": a date, not a paragraph
DATE_START = re.compile(rf"^\d{{1,2}}\.\s+(?:{'|'.join(MONTHS)})\b", re.IGNORECASE)

# The headings, from the top down (their level in the heading stack)
SECTION_HEADING = re.compile(r"^\d{1,2}\.\s+\S")  # "4. Guidelines on outsourcing", the first element of a section
TITLE_HEADING = re.compile(r"^(?:Title|Titel)\s+[IVXLCDM]+\b")  # "Title IV - Outsourcing process"
NUMBERED_HEADING = re.compile(r"^\d{1,3}\s+\S")  # "12 Pre-outsourcing analysis"
SUB_HEADING = re.compile(r"^\d{1,3}(?:\.\d{1,3})+\.?\s+\S")  # "12.1 Supervisory conditions for outsourcing"
SECTION, TITLE, NUMBERED, SUB, UNNUMBERED = range(5)

# A footnote reference at the end of a defined term: "Critical or important function 28"
TERM_FOOTNOTE = re.compile(r"(?<=[^\d\s])\s+\d{1,3}$")
# A header cell is a short label, not a sentence
HEADER_CELL_CHARS = 80


def paragraph_units(sections: list[list[dict]]) -> list[DraftUnit]:
    """One unit per numbered paragraph, from the kept elements of the numbered sections, in document order.

    Each list in `sections` is one level-1 section ("1. Compliance and
    reporting obligations", …), its heading first.
    """
    units: list[DraftUnit] = []
    last_number = 0
    for elements in sections:
        headings: list[tuple[int, str]] = []  # (level, heading text)
        current: DraftUnit | None = None
        items = group_tables(elements)
        joined: set[int] = set()  # items already joined to the stray header before them
        for index, element in enumerate(items):
            if index in joined:
                continue
            if element["label"] == "tables":
                if current is not None:
                    current.blocks.extend(guideline_table_blocks(element["tables"]))
                else:
                    note(set().union(*(element_positions(table) for table in element["tables"])), "before_first_paragraph")
                continue
            text = clean(element["text"])
            if not text:
                continue
            if index == 0 and is_heading(element, text) and SECTION_HEADING.match(text):
                headings = [(SECTION, text)]
                continue
            number = paragraph_number(element, text)
            if number is not None and number > last_number:
                last_number = number
                current = DraftUnit(f"paragraph#{number:03d}", "paragraph", f"Paragraph {number}", None,
                                    [name for _, name in headings])
                units.append(current)
                marker = (element.get("marker") or "").strip()
                body = text[len(marker):].strip() if marker and text.startswith(marker) else text
                body = body if marker else PARAGRAPH_IN_TEXT.sub("", body, count=1)
                if body:
                    current.blocks.append(Block(MERGED_POINTS.sub(";\n", body), element_pages(element),
                                                elements=element_positions(element)))
                continue
            if number is not None:
                note(element, "paragraph_number_not_increasing")
            elif is_heading(element, text):
                level = heading_level(text)
                following = next_text(items, index)
                if level == UNNUMBERED and current is not None and following and following[1][:1].islower():
                    # "Function" + "means any processes …": a defined term, not a heading
                    after, definition = following
                    current.blocks.append(Block(f"{text} {definition}", element_pages(element) | element_pages(items[after]),
                                                elements=element_positions(element) | element_positions(items[after])))
                    note(element, "stray_header_as_text")
                    note(items[after], "stray_header_as_text")
                    joined.add(after)
                    continue
                headings = [(old, name) for old, name in headings if old < level] + [(level, text)]
                current = None  # a heading ends the paragraph
                continue
            if current is not None:
                current.blocks.append(text_block(element))
            else:
                note(element, "before_first_paragraph")
    return units


# --- paragraphs and headings ---------------------------------------------------------------

def paragraph_number(element: dict, text: str) -> int | None:
    """The number of a paragraph that starts here: "75." as list marker or at the start of the text."""
    if element["label"] not in ("list_item", "text"):
        return None
    marker = (element.get("marker") or "").strip()
    if marker:
        match = PARAGRAPH_MARKER.match(marker)
        return int(match[1]) if match else None
    match = PARAGRAPH_IN_TEXT.match(text)
    return int(match[1]) if match and not DATE_START.match(text) else None


def is_heading(element: dict, text: str) -> bool:
    return element["label"] in ("section_header", "title") and len(text) <= 250


def heading_level(text: str) -> int:
    """Where a heading goes in the heading stack: Title above "12", "12" above "12.1", unnumbered ones last."""
    if TITLE_HEADING.match(text):
        return TITLE
    if SUB_HEADING.match(text):
        return SUB
    if NUMBERED_HEADING.match(text):
        return NUMBERED
    return UNNUMBERED


def next_text(items: list[dict], index: int) -> tuple[int, str] | None:
    """The index and cleaned text of the next item with text, if it is a text element."""
    for after in range(index + 1, len(items)):
        if items[after]["label"] == "tables":
            return None
        text = clean(items[after]["text"])
        if text:
            return (after, text) if items[after]["label"] == "text" else None
    return None


# --- tables ------------------------------------------------------------------------------

def has_header(row: list[str]) -> bool:
    """Is the first row a header: short labels, no sentence?"""
    cells = [clean(cell) for cell in row if clean(cell)]
    return bool(cells) and all(len(cell) <= HEADER_CELL_CHARS and not cell.endswith(".") for cell in cells)


def guideline_table_blocks(tables: list[dict]) -> list[Block]:
    """The blocks of a table inside a paragraph that may run over several pages.

    With a header row: Markdown rows under it, like in articles. Without one
    (the first row is already content, as in a list of definitions): every
    row is a block of its own, nothing is taken for a header. A row whose
    first cell is empty continues the row before: over a page break, and in
    two-column tables also within a page.
    """
    if not tables[0]["rows"]:
        return []
    if has_header(tables[0]["rows"][0]):
        return table_blocks(*annex_table_rows(tables))
    note(set().union(*(element_positions(table) for table in tables)), "definition_table")
    width = max(len(row) for table in tables for row in table["rows"])
    rows: list[tuple[list[str], set[int], set[int]]] = []
    for number, table in enumerate(tables):
        for position, row in enumerate(table["rows"]):
            if is_footnote_row(row):
                note(table, "table_footnote_row_dropped")
                continue
            cells = table_cells(row) + [""] * (width - len(row))
            if not any(cells):
                continue
            if rows and not cells[0] and (width == 2 or number > 0 and position == 0):
                previous, pages, elements = rows[-1]
                rows[-1] = ([" ".join(part for part in (old, new) if part) for old, new in zip(previous, cells)],
                            pages | {table["page"]}, elements | element_positions(table))
                if number > 0 and position == 0:
                    note(table, "table_row_over_page_break")
                continue
            rows.append((cells, {table["page"]}, element_positions(table)))
    return [Block(definition(cells, elements) if width == 2 else markdown_row(cells), pages, elements=elements)
            for cells, pages, elements in rows]


def definition(cells: list[str], elements: set[int]) -> str:
    """One row of a definitions table: "Term: Definition", or "Term means …" if the definition goes on the term."""
    term, text = cells
    if TERM_FOOTNOTE.search(term):
        term = TERM_FOOTNOTE.sub("", term)
        note(elements, "footnote_reference_dropped")
    if not term or not text:
        return term or text
    return f"{term} {text}" if text[:1].islower() else f"{term}: {text}"
