"""Step 2c: the annex section -> annex units.

annex_units runs three steps:

    1. put captions back in front of their table   captions_first
    2. cut the section into annexes                 split_annexes
       ("ANNEX I" / "ANHANG 2"; content before any heading is Annex I)
    3. walk through each annex                      AnnexBuilder.build
       and open a new unit whenever its context changes

Inside every annex the same detectors run: PART / TEIL N, Section / Abschnitt N,
template sections ("… template B_01.01 – …"), all-capital headings, EU templates
and column-definition tables. Nothing depends on one document. The units:

    Annex <ROMAN>                 annex prose and tables, one unit per context
    Annex <ROMAN> – B_05.01.0090  one per row of a column-definition table (tables.py)
    Template EU <CODE>            a template that starts with "Template EU OV1",
                                  "Table EU OVA", "Meldebogen EU KM1", "Tabelle EU-OVB"

Headings in a list of contents (contents_list) start nothing: they stay text.
"""
import re

from compliance_search.ingestion.chunking.decisions import note
from compliance_search.ingestion.chunking.text.cleaning import clean
from compliance_search.ingestion.chunking.text.patterns import ANNEX_START, HEADING_LABELS
from compliance_search.ingestion.chunking.units.tables import (
    annex_table_rows,
    is_column_table,
    read_columns,
    table_blocks,
)
from compliance_search.ingestion.chunking.units.draft import (
    Block,
    DraftUnit,
    element_pages,
    element_positions,
    text_block,
)

# Context headings inside an annex
PART = re.compile(r"^(?:PART|TEIL)\s+(\d+|[IVXLC]+)\b\.?\s*[-–—:]?\s*(.*)$")
SECTION = re.compile(r"^(?:Section|SECTION|Abschnitt|ABSCHNITT)\s+(\d+|[IVXLC]+)\b\.?\s*[-–—:]?\s*(.*)$")
# A template section: "… template B_01.01 - Name", "… Meldebogen B_01.01 – Name" or "B_01.01 – Name"
TEMPLATE_SECTION = re.compile(
    r"^(?:.{0,80}?\b(?:templates?|meldebogens?|vorlagen?)\s+)?([A-Z]_\d\d\.\d\d)(?!\.\d)\s*[-–—]\s*(\S.*)$",
    re.IGNORECASE,
)
# A Pillar 3 template or table heading: the code as keys.TEMPLATE reads it
EU_TEMPLATE = re.compile(
    r"^(?:Template|Table|Meldebogen|Tabelle)\s+EU[ _-]?"
    r"(?:([A-Z][A-Za-z]{1,5}) ?(\d{1,2}[a-z]?)|([A-Z]{3,4}))\b(.*)$",  # "EU CVA 1" is EU CVA1
    re.IGNORECASE,
)
# Marks the title split off an "ANNEX I – Title" line: no guess, so no decision note
TITLE_ON_HEADING_LINE = "title_on_heading_line"
TOC_MIN_HEADINGS = 3  # this many headings in a row without text between them are a list of contents
# An entry of a list of contents that is no heading of ours ("Template 1: Banking book …", "Table 2 - …")
LIST_ENTRY = re.compile(r"^(?:Template|Table|Meldebogen|Tabelle|Section|Abschnitt|PART|TEIL|ANNEX|ANHANG)\b")


def annex_units(elements: list[dict]) -> list[DraftUnit]:
    """All units of the annex section, annex by annex."""
    units = []
    for number, heading, body in split_annexes(captions_first(elements)):
        units.extend(AnnexBuilder(number, heading).build(body))
    return units


# --- 1. captions in front of their table ------------------------------------------------

def above(caption: dict, table: dict) -> bool:
    """Does the caption stand above the table on the page (by their bounding boxes)?"""
    first, second = caption.get("bbox"), table.get("bbox")
    if not first or not second or caption["page"] != table["page"]:
        return False
    if first.get("coord_origin", "BOTTOMLEFT") == "BOTTOMLEFT":
        return first["b"] >= second["t"] - 2
    return first["b"] <= second["t"] + 2


def captions_first(elements: list[dict]) -> list[dict]:
    """Put a caption back in front of the table it stands above (32024R3172: Docling emits it after)."""
    result: list[dict] = []
    for element in elements:
        if element["label"] == "caption" and result and result[-1]["label"] == "table" and above(element, result[-1]):
            result.insert(len(result) - 1, element)
            note(element, "caption_moved_before_table")
        else:
            result.append(element)
    return result


# --- 2. one list of elements per annex ---------------------------------------------------

def is_annex_heading(element: dict, text: str) -> bool:
    """"ANNEX I" / "ANHANG 2", optionally with a title. chunking/sections.py uses it to find where the annexes start."""
    return element["label"] in HEADING_LABELS and len(text) <= 200 and bool(ANNEX_START.match(text))


def roman(number: int) -> str:
    """1 to 3999 as a Roman numeral, so "ANHANG 2" and "ANNEX II" give the same key."""
    numerals = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
                (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
    result = ""
    for value, numeral in numerals:
        while number >= value:
            result += numeral
            number -= value
    return result


def annex_number(text: str) -> str:
    """The number of an annex heading as a Roman numeral: "ANHANG 2" -> "II"."""
    raw = ANNEX_START.match(text).group(1)
    return roman(int(raw)) if raw.isdigit() else raw.upper()


def split_annexes(elements: list[dict]) -> list[tuple[str, str, list[dict]]]:
    """(number, heading word + number, elements) per annex; content before any heading is Annex I."""
    annexes: list[tuple[str, str, list[dict]]] = []
    for element in elements:
        text = clean(element["text"])
        if is_annex_heading(element, text):
            match = ANNEX_START.match(text)
            word = text.split()[0]
            heading = f"{word} {annex_number(text)}"
            rest = text[match.end():].strip(" -–—:")
            # the title on the heading line becomes the first element (TITLE_ON_HEADING_LINE marks it)
            content = [{**element, "label": "section_header", "text": rest, TITLE_ON_HEADING_LINE: True}] if rest else []
            annexes.append((annex_number(text), heading, content))
        elif annexes:
            annexes[-1][2].append(element)
        else:  # 32024R3172: the first annex starts without a heading
            annexes.append(("I", "Annex I", [element]))
            note(element, "annex_without_heading")
    return annexes


# --- 3. headings inside an annex ---------------------------------------------------------

def can_be_heading(element: dict, text: str) -> bool:
    """Docling labels a heading line as section header, caption, text or a list item without marker."""
    labels = (*HEADING_LABELS, "list_item")
    return element["label"] in labels and not (element.get("marker") or "").strip() and 0 < len(text) <= 250


def is_context_heading(text: str) -> bool:
    """PART / TEIL, Section / Abschnitt, a template section or an EU template heading."""
    return bool(PART.match(text) or SECTION.match(text) or TEMPLATE_SECTION.match(text) or EU_TEMPLATE.match(text))


def eu_template(text: str) -> tuple[str, str] | None:
    """Code and title of a Pillar 3 template heading: ("OV1", "Overview of RWEAs"), or None."""
    match = EU_TEMPLATE.match(text)
    if not match:
        return None
    code = f"{match[1]}{match[2]}" if match[1] else match[3]
    rest = match[4]
    # "EU CR10.1" or "EU CR1-A": the suffix belongs to the name of the template, keep the whole line
    title = text if re.match(r"^[.\-]\w", rest) else rest.strip(" -–—:")
    return code.upper() if not match[1] else code, title


def is_capital_heading(element: dict, text: str) -> bool:
    """An all-capital section header of two words or more ("TEMPLATE-SPECIFIC INSTRUCTIONS")."""
    letters_only = re.sub(r"[^A-Za-zÄÖÜäöüß]", "", text)
    return (element["label"] == "section_header" and len(text.split()) >= 2 and len(letters_only) >= 4
            and letters_only.isupper() and len(text) <= 150)


def contents_list(body: list[dict]) -> set[int]:
    """Indices of a list of contents: three or more headings in a row with only short lines between them.

    Its headings are list entries, not the start of sections or templates. The
    last heading of such a run stays a heading when text or a table follows it.
    """
    listed: set[int] = set()
    run: list[int] = []
    headings: list[int] = []

    def close(followed_by_content: bool) -> None:
        if len(headings) >= TOC_MIN_HEADINGS:
            end = headings[-1] if followed_by_content else run[-1] + 1
            listed.update(index for index in run if index < end)
        run.clear()
        headings.clear()

    for index, element in enumerate(body):
        text = clean(element["text"])
        if element["label"] != "table" and can_be_heading(element, text) and is_context_heading(text):
            run.append(index)
            headings.append(index)
        elif run and element["label"] != "table" and (
                len(text) <= 120 and not text.endswith((".", ";")) or LIST_ENTRY.match(text) and len(text) <= 250):
            run.append(index)  # another entry, or the second line of a long entry
        else:
            close(followed_by_content=True)
    if run:
        close(followed_by_content=False)
    return listed


# --- 3. walking through one annex ---------------------------------------------------------

class AnnexBuilder:
    """Walks through one annex and opens a new unit whenever its context changes.

    The context is the annex heading, the PART, the Section and the template
    section above the current element (headings()). build() goes element by
    element: a table goes to add_columns or add, a heading to heading(), every
    other element to paragraph().
    """

    def __init__(self, number: str, heading: str):
        self.number = number
        self.annex_heading = heading
        self.part: str | None = None
        self.section: str | None = None
        self.template_section: tuple[str, str] | None = None  # (code, heading)
        self.units: list[DraftUnit] = []
        self.current: DraftUnit | None = None  # the open unit, None after a context change
        self.pending_template: tuple[str, str, Block] | None = None  # EU template heading without content yet
        self.template_unit: DraftUnit | None = None

    def build(self, body: list[dict]) -> list[DraftUnit]:
        """All units of this annex, from its elements."""
        index = 0
        # The annex title: the section header right after the annex heading
        title = self.next_title(body, 0)
        if title:
            self.annex_heading = f"{self.annex_heading} – {title}"
            if not body[0].get(TITLE_ON_HEADING_LINE):
                note(body[0], "annex_title_from_next_line")
            index = 1
        listed = contents_list(body)
        while index < len(body):
            element = body[index]
            text = clean(element["text"])
            if index in listed:
                note(element, "contents_list")
                index += self.paragraph(element)
                continue
            if element["label"] == "table":
                tables = [element]
                while index + 1 < len(body) and body[index + 1]["label"] == "table":
                    index += 1
                    tables.append(body[index])
                if is_column_table(tables):
                    self.add_columns(tables)
                else:
                    self.add(table_blocks(*annex_table_rows(tables)))
                index += 1
                continue
            index += self.heading(body, index, element, text) or self.paragraph(element)
        self.flush_pending_template()
        return self.units

    # --- headings: change the context ---

    def headings(self) -> list[str]:
        """The headings that frame what follows, in order."""
        result = [self.annex_heading]
        result += [heading for heading in (self.part, self.section) if heading]
        if self.template_section:
            result.append(self.template_section[1])
        return result

    def next_title(self, body: list[dict], index: int) -> str:
        """The title in the section header after a heading such as "ANNEX I" or "PART 1", if there is one."""
        if index < len(body) and body[index]["label"] == "section_header":
            following = clean(body[index]["text"])
            if following and len(following) <= 250 and not is_context_heading(following):
                return following
        return ""

    def heading(self, body: list[dict], index: int, element: dict, text: str) -> int:
        """Handle a context heading and return how many elements it used (0: no heading)."""
        if not can_be_heading(element, text):
            return 0
        if (match := PART.match(text)) or (match := SECTION.match(text)):
            word = text.split()[0]
            title = match.group(2) or self.next_title(body, index + 1)
            used = 2 if not match.group(2) and title else 1
            if used == 2:
                note(body[index + 1], "annex_title_from_next_line")
            heading = f"{word} {match.group(1)}" + (f" – {title}" if title else "")
            self.context_changed()
            if PART.match(text):
                self.part, self.section = heading, None
            else:
                self.section = heading
            self.template_section = None
            return used
        if template := eu_template(text):
            # A heading without content before it was a list entry: keep it as text
            self.flush_pending_template()
            self.template_unit = None
            block = Block(text, element_pages(element), elements=element_positions(element))
            self.pending_template = (*template, block)
            return 1
        if (match := TEMPLATE_SECTION.match(text)):
            self.context_changed()
            self.template_section = (match.group(1).upper(), text)
            return 1
        if is_capital_heading(element, text):
            note(element, "capital_heading")
            self.context_changed()
            self.part, self.section, self.template_section = text, None, None
            return 1
        return 0

    def context_changed(self) -> None:
        """A new heading: the next block opens a new unit."""
        self.flush_pending_template()
        self.current = None
        self.template_unit = None

    def flush_pending_template(self) -> None:
        """A template heading without content (a list or table of contents) stays text of the unit around it."""
        if self.pending_template:
            _, _, block = self.pending_template
            self.pending_template = None
            note(block.elements, "template_heading_as_text")
            self.prose_unit().blocks.append(block)

    # --- content: add blocks to the right unit ---

    def prose_unit(self) -> DraftUnit:
        """The open "Annex <ROMAN>" unit of the current context; a new one after a context change."""
        if self.current is None:
            key = f"annex#{self.number}"
            if self.template_section:  # other contexts get -2, -3, … from unique_keys
                key += f"-{self.template_section[0]}"
            headings = self.headings()
            title = headings[-1] if len(headings) > 1 else None
            self.current = DraftUnit(key, "annex", f"Annex {self.number}", title, headings)
            self.units.append(self.current)
        return self.current

    def content_unit(self) -> DraftUnit:
        """Where the next block goes: the open EU template, a new one, or the prose unit."""
        if self.pending_template:
            code, name, _ = self.pending_template
            self.pending_template = None
            self.template_unit = DraftUnit(f"annex#{self.number}-EU-{code}", "annex", f"Template EU {code}",
                                           name or None, self.headings())
            self.units.append(self.template_unit)
        return self.template_unit or self.prose_unit()

    def add(self, blocks: list[Block]) -> None:
        self.content_unit().blocks.extend(blocks)

    def add_columns(self, tables: list[dict]) -> None:
        """A column-definition table: one unit per column code."""
        self.flush_pending_template()
        note(set().union(*(element_positions(table) for table in tables)), "column_table")
        for column in read_columns(tables):
            self.units.append(DraftUnit(f"annex#{column.code}", "annex", f"Annex {self.number} – {column.code}",
                                        column.name or None, self.headings(),
                                        [Block(column.text(), column.pages, elements=column.elements)]))
        self.current = None  # text after the table opens a new unit in the same context

    def paragraph(self, element: dict) -> int:
        self.add([text_block(element)])
        return 1
