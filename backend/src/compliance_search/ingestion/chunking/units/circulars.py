"""Step 2e: BaFin circulars -> one unit per module (MaRisk) or per chapter (BAIT, VAIT).

BaFin circulars come in two shapes, told apart by their level-1 sections
(sections.py: label_circular_sections), never by the document id:

A. Module circulars (MaRisk): a general part from "AT 1" and a special part
   from "BT 1". Every module heading "AT 4.3.4 Datenmanagement …" starts a
   unit ("AT 4.3.4", key module#AT_4.3.4); the grader cites the module
   (keys.normalize_article: "AT 4.3.4 Tz. 2" -> AT 4.3.4). The modules above
   it go into its headings, from the top down:

       "BT 1 Besondere Anforderungen an das interne Kontrollsystem"
       → "BTO Anforderungen an die Aufbau- und Ablauforganisation"   (a group without number)
       → "BTO 1 Kreditgeschäft"
       → "BTO 1.2 Anforderungen an die Prozesse im Kreditgeschäft"   → unit BTO 1.2.1

   A module whose own text comes before its first sub-module (AT 1, BT 1,
   BTO 1.2) is a unit too; one with no text of its own makes no chunk. The
   text under a group heading ("BTO …", "BTR …") belongs to the module above
   it: label "BT 1", key module#BT_1_BTO. Headings without a module code
   ("Risk concentrations" in the explanations of the English MaRisk) stay
   text of the module they stand in.

B. Chapter circulars (BAIT, VAIT): after "II. Anforderungen" / "II.
   Requirements" the chapters have unnumbered headings ("IT-Strategie") and
   numbered paragraphs "1.1.", "1.2.", "2.1." … The grader cites the chapter
   (keys.normalize_article: "Tz. 4.4" -> ch:4), so every chapter is a unit
   ("Chapter 4", key chapter#04). A chapter starts at the first paragraph
   "N.M." whose N is higher than the chapter before; its title is the
   unnumbered heading right before it. A heading is held back until the next
   paragraph number shows what it is: the title of the next chapter, or a
   heading inside the current one ("Geeignete Vorkehrungen sind z. B.:").
   Text between a chapter title and the chapter's first paragraph continues
   the chapter before (the end of its explanations, which Docling read after
   the next heading).

Layout tables: the two-column layout of requirement and explanation (and a
column with the paragraph number) is often read by Docling as a table whose
first row is already content. Such a table is read row by row: each cell
with text becomes a paragraph of the unit, a cell that only holds the
paragraph number ("4.5.", "1") goes in front of the cell after it, and a cell
that Docling repeated in the next column is kept once. A table with a real
header row stays a Markdown table.
"""
import re
from dataclasses import dataclass, field

from compliance_search.ingestion.chunking.decisions import note
from compliance_search.ingestion.chunking.text.cleaning import clean
from compliance_search.ingestion.chunking.units.draft import (
    Block,
    DraftUnit,
    element_pages,
    element_positions,
    text_block,
)
from compliance_search.ingestion.chunking.units.paragraphs import has_header
from compliance_search.ingestion.chunking.units.tables import (
    annex_table_rows,
    is_footnote_row,
    table_blocks,
    table_cells,
)

# --- module circulars (MaRisk) ---
# The module codes, as the grader reads them (keys.MODULE). A code that starts with another code
# (BTO, BTR start with BT) is a group inside a module of the shorter code (BT 1).
MODULE_PREFIXES = ("AT", "BTO", "BTR", "BT")
_PREFIX = "|".join(MODULE_PREFIXES)
# "AT 4.3.4 Datenmanagement, Datenqualität …", "BTO 1.3 Anforderungen an Verfahren …"
MODULE_HEADING = re.compile(rf"^({_PREFIX})\s+(\d{{1,2}}(?:\.\d{{1,2}})*)\s+(\S.*)$")
# "BTO Anforderungen an die Aufbau- und Ablauforganisation": a group heading, without number
GROUP_HEADING = re.compile(rf"^({_PREFIX})\s+([A-ZÄÖÜ][^\d]*)$")
# A cross reference in prose, not a heading: "BTO 1.1 number 7: …", "AT 2.2 Tz. 1", "BTR 2.1 Nr. 3 …"
REFERENCE_WORD = re.compile(r"^(?:numbers?|no\.|item|Tz\.|Textziffer|Abs\.|Absatz|Nr\.|Satz|sentence)(?:\s|$)",
                            re.IGNORECASE)
END_PUNCTUATION = (".", ",", ";", ":")
MAX_HEADING_CHARS = 200

# --- chapter circulars (BAIT, VAIT) ---
# The first element of the requirements section: "II. Anforderungen", "II. Requirements"
REQUIREMENTS_HEADING = re.compile(r"^II\.\s+(?:Requirements|Anforderungen)\b")
# A paragraph "4.5." or "4.5. Die Funktion …": chapter 4, paragraph 5 ("16.12.2024" is a date, not one)
CHAPTER_PARAGRAPH = re.compile(r"^(\d{1,2})\.(\d{1,2})\.?(?=\s|$)")
# The heading of a repealed chapter: "[aufgehoben]", "[Repealed]"
REPEALED = re.compile(r"^\[\s*(?:aufgehoben|repealed|weggefallen|deleted)\s*\]$", re.IGNORECASE)

# --- layout tables ---
# A cell that only holds a paragraph number: "1", "4.5."
NUMBER_CELL = re.compile(r"^\d{1,2}(?:\.\d{1,2})*\.?$")
HEADING_LABELS = ("section_header", "title")


@dataclass
class Piece:
    """One element of the section, or one row of a layout table, on its way into a unit."""

    text: str  # the cleaned text: the element text, or the first block of a table row
    blocks: list[Block]
    element: dict  # the element it came from (a table for a table row), for the label and the notes
    heading: bool = False  # Docling labelled it a heading
    positions: set[int] = field(default_factory=set)


def circular_units(sections: dict[str, list[dict]]) -> list[DraftUnit]:
    """The units of a BaFin circular: modules if it has the AT / BT parts, else the chapters of its requirements."""
    if sections["general_part_AT"] or sections["special_part_BT"]:
        return module_units(sections["general_part_AT"] + sections["special_part_BT"])
    return chapter_units(sections["requirements"])


# --- pieces: elements and the rows of layout tables --------------------------------------------

def pieces(elements: list[dict]) -> list[Piece]:
    """The elements as pieces; a layout table gives one piece per row, a table with a header one per table."""
    result = []
    for element in elements:
        if element["label"] == "table":
            result.extend(table_pieces(element))
            continue
        text = clean(element["text"])
        if not text:
            continue
        block = Block(text, element_pages(element), elements=element_positions(element)) \
            if element["label"] in HEADING_LABELS else text_block(element)
        result.append(Piece(block.text, [block], element, element["label"] in HEADING_LABELS,
                            element_positions(element)))
    return result


def table_pieces(table: dict) -> list[Piece]:
    """A table of a circular: one piece per row of a layout table, or one piece with its Markdown rows."""
    rows = table.get("rows") or []
    if not rows:
        return []
    if len(rows) > 1 and has_header(rows[0]):
        blocks = table_blocks(*annex_table_rows([table]))
        return [Piece(blocks[0].text if blocks else "", blocks, table, positions=element_positions(table))]
    note(table, "layout_table_flattened")
    result = []
    for row in rows:
        if is_footnote_row(row):
            note(table, "table_footnote_row_dropped")
            continue
        blocks = [Block(text, element_pages(table), elements=element_positions(table)) for text in layout_row(row)]
        if blocks:
            result.append(Piece(blocks[0].text, blocks, table, positions=element_positions(table)))
    return result


def layout_row(row: list[str]) -> list[str]:
    """The paragraphs of one row of a layout table: a number cell joined with the cell after it, repeats removed."""
    cells = [cell for cell in table_cells(row) if cell]
    texts: list[str] = []
    number = ""
    previous = ""  # the cell before, as Docling read it
    for cell in cells:
        if NUMBER_CELL.match(cell) and not number and not texts:
            number = cell
            continue
        if cell == previous:
            continue  # Docling repeated a cell that spans two columns
        previous = cell
        if number:
            cell, number = f"{number} {cell}", ""
        texts.append(cell)
    if number:
        texts.append(number)
    return texts


# --- A. modules (MaRisk) -----------------------------------------------------------------------

def module_heading(element: dict, text: str) -> tuple[str, str, str] | None:
    """(prefix, number, title) of a module heading "AT 4.3.4 Datenmanagement …", or None.

    Also a text line: Docling labels some module headings as text (BTO 1.3 in
    RS-06-2024-BA_DE). A cross reference is no heading: its title starts in
    lower case or with "number", "Tz." …, or it ends like a sentence.
    """
    if element["label"] not in ("section_header", "title", "text") or len(text) > MAX_HEADING_CHARS:
        return None
    match = MODULE_HEADING.match(text)
    if not match:
        return None
    title = match[3]
    if not title[:1].isupper() or REFERENCE_WORD.match(title) or title.endswith(END_PUNCTUATION):
        return None
    return match[1], match[2], title


def group_heading(element: dict, text: str) -> tuple[str, str] | None:
    """(prefix, title) of a group heading without number ("BTO Anforderungen an …"), or None."""
    if element["label"] not in HEADING_LABELS or len(text) > MAX_HEADING_CHARS or text.endswith(END_PUNCTUATION):
        return None
    match = GROUP_HEADING.match(text)
    return (match[1], match[2]) if match else None


def is_nested(prefix: str) -> bool:
    """Is the prefix a group inside a module of a shorter prefix (BTO and BTR inside BT 1)?"""
    return any(prefix != other and prefix.startswith(other) for other in MODULE_PREFIXES)


def module_level(prefix: str, number: str | None) -> int:
    """The place of a heading in the heading stack: AT 4 above AT 4.3; BT 1 above the group BTO above BTO 1.

    A group of a top prefix ("AT …" without number) stands above all its modules.
    """
    base = 2 if is_nested(prefix) else 0
    return base + (len(number.split(".")) if number else 0)


@dataclass
class StackEntry:
    level: int
    code: str | None  # "BTO 1.2"; None for a group heading
    text: str  # the heading as it stands in the document


def module_units(elements: list[dict]) -> list[DraftUnit]:
    """One unit per module of a module circular, from the kept elements of its AT and BT parts."""
    units: list[DraftUnit] = []
    stack: list[StackEntry] = []
    current: DraftUnit | None = None
    for piece in pieces(elements):
        element = piece.element
        module = module_heading(element, piece.text) if element["label"] != "table" else None
        if module:
            prefix, number, title = module
            if element["label"] == "text":
                note(element, "module_heading_as_text")
            level = module_level(prefix, number)
            stack = [entry for entry in stack if entry.level < level]
            code = f"{prefix} {number}"
            current = DraftUnit(f"module#{code.replace(' ', '_')}", "module", code, title,
                                [entry.text for entry in stack])
            units.append(current)
            stack.append(StackEntry(level, code, piece.text))
            continue
        group = group_heading(element, piece.text) if element["label"] != "table" else None
        if group:
            prefix, _ = group
            level = module_level(prefix, None)
            stack = [entry for entry in stack if entry.level < level]
            parent = next((entry for entry in reversed(stack) if entry.code), None)
            current = None
            if parent:
                # The introduction of the group belongs to the module above it (BT 1)
                current = DraftUnit(f"module#{parent.code.replace(' ', '_')}_{prefix}", "module", parent.code,
                                    piece.text, [entry.text for entry in stack])
                units.append(current)
                note(element, "module_group_text")
            stack.append(StackEntry(level, None, piece.text))
            continue
        if current is not None:
            current.blocks.extend(piece.blocks)
        else:
            note(piece.positions, "before_first_module")
    return units


# --- B. chapters (BAIT, VAIT) ------------------------------------------------------------------

def chapter_paragraph(piece: Piece) -> tuple[int, int] | None:
    """(chapter, paragraph) of a piece that starts a paragraph "4.5.", or None."""
    if piece.heading:
        return None
    marker = (piece.element.get("marker") or "").strip()
    match = CHAPTER_PARAGRAPH.match(marker) or CHAPTER_PARAGRAPH.match(piece.text)
    return (int(match[1]), int(match[2])) if match and int(match[2]) > 0 else None


def is_title_candidate(piece: Piece) -> bool:
    """Could the heading be the title of a chapter: no requirements heading, no "[aufgehoben]", no sentence?"""
    text = piece.text
    return (piece.heading and len(text) <= MAX_HEADING_CHARS and not text.endswith(END_PUNCTUATION)
            and not REQUIREMENTS_HEADING.match(text) and not REPEALED.match(text))


def chapter_units(elements: list[dict]) -> list[DraftUnit]:
    """One unit per chapter of a chapter circular, from the kept elements of its requirements section."""
    units: list[DraftUnit] = []
    headings: list[str] = []
    current: DraftUnit | None = None
    chapter = 0
    held: list[Piece] = []  # a heading that may be the next chapter title, and the pieces after it

    def add(target: list[Piece]) -> None:
        """Add pieces to the current chapter; before the first chapter they belong to none."""
        for piece in target:
            if current is not None:
                current.blocks.extend(piece.blocks)
            else:
                note(piece.positions, "before_first_chapter")

    def release() -> None:
        """The held heading was no chapter title: it and the pieces after it stay in the current chapter."""
        nonlocal held
        if held:
            note(held[0].positions, "heading_inside_chapter")
            add(held)
        held = []

    for index, piece in enumerate(pieces(elements)):
        if index == 0 and piece.heading and REQUIREMENTS_HEADING.match(piece.text):
            headings = [piece.text]
            continue
        if piece.heading and REPEALED.match(piece.text):
            release()
            note(piece.positions, "repealed_chapter_heading")
            continue
        if is_title_candidate(piece):
            release()
            held = [piece]
            continue
        found = chapter_paragraph(piece)
        if found and found[0] > chapter:
            title, between = (held[0], held[1:]) if held else (None, [])
            if title is None:
                note(piece.positions, "chapter_without_title")
            else:
                note(title.positions, "chapter_title_from_heading")
            if between and current is not None:
                note(set().union(*(item.positions for item in between)), "text_before_chapter_kept_in_previous")
                add(between)
                between = []
            chapter = found[0]
            current = DraftUnit(f"chapter#{chapter:02d}", "chapter", f"Chapter {chapter}",
                                title.text if title else None, list(headings))
            units.append(current)
            held = []
            add(between + [piece])
            continue
        if found:
            release()  # a paragraph of the current chapter: the held heading was inside it
            add([piece])
        elif held:
            held.append(piece)
        else:
            add([piece])
    release()
    return units
