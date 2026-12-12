"""Tables: Docling tables as unit blocks. Used by articles.py and annexes.py.

A Docling table element has "rows" (lists of cells, the first row is the
header) and a "page". A table that runs over several pages arrives as several
table elements in a row; the functions here take that list.

Two kinds of table:

- Markdown tables (annex_table_rows + table_blocks): every row becomes one
  block under the table header, merged over page breaks. Articles and most
  annex tables.
- Column-definition tables (is_column_table + read_columns): every row defines
  one column code like B_05.01.0090, and each becomes a unit of its own
  (annexes.py). A table is one when most rows start a cell with a code and no
  code is defined twice; tables where a code repeats (examples, crosswalks) or
  that carry no codes stay Markdown tables.

Docling repairs in column-definition tables (all document-agnostic):
1. The column code is looked for in every cell (shifted or rotated columns).
2. "CODE Name" in one cell is split into code and name.
3. Rows without a code continue the previous column across a page break, and
   text that leaked into a repeated header cell goes back to that column.
4. Footnote rows (the same footnote text in every cell) are dropped.

Every row and every column remembers the positions of the table elements its
text came from (like its pages), for the pipeline trace (chunker.py).
"""
import re
from collections import Counter
from dataclasses import dataclass, field

from compliance_search.ingestion.chunking.decisions import note
from compliance_search.ingestion.chunking.text.cleaning import clean
from compliance_search.ingestion.chunking.text.patterns import FOOTER_JUNK, FOOTNOTE
from compliance_search.ingestion.chunking.units.draft import Block, element_positions

# A column code at the start of a cell, as keys.COLUMN reads it
COLUMN_CODE = re.compile(r"^([A-Z])[_ ]?(\d\d\.\d\d)\.(\d{4})\b\s*(.*)$", re.DOTALL)
# A point "(a)" in a cell of its own
POINT_MARKER = re.compile(r"^\([a-z]{1,4}\)$")
# A field that starts in the middle of a sentence or continues a numbered list (2., 3., …, (b), …)
CONTINUES_PREVIOUS = re.compile(r"^(?:[a-zäöüß]|(?:[2-9]|\d{2,})\.\s|\([b-z]\)\s)")
SENTENCE_START = re.compile(r"(?<=[.;:])\s+(?=[A-ZÄÖÜ])")


# --- small helpers -------------------------------------------------------------------

def join(*parts: str) -> str:
    """The non-empty parts, separated by a space."""
    return " ".join(part for part in parts if part)


def letters(text: str) -> str:
    """Only letters and digits, lower case: compares header cells across pages."""
    return re.sub(r"[\W_]+", "", text).lower()


def table_cells(row: list[str]) -> list[str]:
    return [clean(cell) for cell in row]


def is_footnote_row(row: list[str]) -> bool:
    """Repair 4: a footnote that Docling put into a table, the same text in every cell."""
    cells = [cell for cell in row if cell.strip()]
    return bool(cells) and len(set(cells)) == 1 and len(row) > 1 and bool(FOOTNOTE.match(cells[0]))


def body_rows(table: dict) -> list[list[str]]:
    """The cleaned rows under the header, without footnote rows."""
    rows = []
    for row in table["rows"][1:]:
        if is_footnote_row(row):
            note(table, "table_footnote_row_dropped")
        else:
            rows.append(table_cells(row))
    return rows


# --- Markdown tables -------------------------------------------------------------------

def markdown_row(cells: list[str]) -> str:
    return "| " + " | ".join(cell.replace("|", "\\|") for cell in cells) + " |"


def markdown_header(cells: list[str]) -> str:
    return markdown_row(cells) + "\n" + "|" + "---|" * len(cells)


def leading_header_rows(first: dict, later: dict) -> int:
    """How many rows at the top of a continuation table repeat the header rows of the first table."""
    count = 0
    for index in range(min(3, len(first["rows"]), len(later["rows"]))):
        old = [letters(cell) for cell in first["rows"][index] if letters(cell)]
        new = [letters(cell) for cell in later["rows"][index] if letters(cell)]
        same_text = "".join(old) == "".join(new)
        overlap = sum(1 for cell in new if cell in old)
        if not new or not (same_text or overlap * 2 >= len(new) and (index == 0 or overlap == len(new))):
            break
        count += 1
    return count


# One row of a Markdown table: its cells, its pages and the positions of the table elements it came from
TableRow = tuple[list[str], set[int], set[int]]


def annex_table_rows(tables: list[dict]) -> tuple[list[str], list[TableRow]]:
    """Header and rows of a table that runs over several pages.

    A point marker "(a)" in a column of its own is joined with the next cell, so
    every page has the same columns. The repeated header of a later page is
    dropped, and a first row with an empty first cell continues the row before
    (it then has the pages and element positions of both tables).
    """
    header: list[str] = []
    rows: list[TableRow] = []
    for number, table in enumerate(tables):
        skip = 1 if number == 0 else leading_header_rows(tables[0], table)
        page_header = [clean(cell) for cell in table["rows"][0] if clean(cell)] if table["rows"] else []
        body = []
        for row in table["rows"][skip:]:
            if is_footnote_row(row):
                note(table, "table_footnote_row_dropped")
                continue
            cells = table_cells(row)
            if len(cells) > 1 and POINT_MARKER.match(cells[0]):
                cells = [join(cells[0], cells[1]), *cells[2:]]
            body.append(cells)
        if number == 0:
            width = max((len(cells) for cells in body), default=len(page_header))
            if len(page_header) > width:  # "… in column" + "B_01.02.0110" in two header cells
                page_header = page_header[:width - 1] + [join(*page_header[width - 1:])]
            header = page_header
        for position, cells in enumerate(body):
            if position == 0 and number > 0 and cells and not cells[0] and rows:
                previous, pages, elements = rows[-1]  # the row before runs on across the page break
                width = max(len(previous), len(cells))
                previous, cells = previous + [""] * (width - len(previous)), cells + [""] * (width - len(cells))
                rows[-1] = ([join(old, new) for old, new in zip(previous, cells)], pages | {table["page"]},
                            elements | element_positions(table))
                note(table, "table_row_over_page_break")
                continue
            rows.append((cells, {table["page"]}, element_positions(table)))
    width = max([len(header), *(len(cells) for cells, _, _ in rows)])
    header = header + [""] * (width - len(header))
    return header, [(cells + [""] * (width - len(cells)), pages, elements) for cells, pages, elements in rows]


def table_blocks(header: list[str], rows: list[TableRow]) -> list[Block]:
    """One block per row, each carrying the Markdown header of the table."""
    markdown = markdown_header(header)
    return [Block(markdown_row(cells), set(pages), markdown, set(elements)) for cells, pages, elements in rows]


# --- column-definition tables -------------------------------------------------------------

def find_code(cells: list[str]) -> tuple[int, str, str] | None:
    """Index, column code and trailing text of the first cell that starts with a column code."""
    for index, cell in enumerate(cells):
        match = COLUMN_CODE.match(cell)
        if match:
            return index, f"{match[1]}_{match[2]}.{match[3]}", match[4].strip()
    return None


def is_column_table(tables: list[dict]) -> bool:
    """Do the rows of these tables define column codes, each once?

    At least half of the rows that have text start a cell with a column code,
    and no code repeats. Example and crosswalk tables, where a code is a value
    that repeats, or tables keyed by other codes ("R0010"), stay Markdown tables.
    """
    codes = []
    filled = 0
    for table in tables:
        for cells in body_rows(table):
            if not any(cells):
                continue
            filled += 1
            found = find_code(cells)
            if found:
                codes.append(found[1])
    return bool(codes) and len(codes) == len(set(codes)) and len(codes) * 2 >= filled


@dataclass
class Column:
    """One row of a column-definition table: a column code and its fields."""

    code: str
    values: dict[str, str]  # field name -> text, in header order
    pages: set[int]
    elements: set[int] = field(default_factory=set)  # positions of the table elements its text came from

    @property
    def name(self) -> str:
        """The first text field after the code: the column name."""
        return next((value for value in list(self.values.values())[1:] if value), "")

    def text(self) -> str:
        return "\n".join(f"{name}: {value}" for name, value in self.values.items())


def header_fields(tables: list[dict]) -> list[str]:
    """Field names of a column-definition table: the widest header, most common first.

    The code field comes first, named after the header cell above the codes.
    """
    headers = [tuple(table_cells(table["rows"][0])) for table in tables if table["rows"]]
    width = max(len(header) for header in headers)
    header = Counter(header for header in headers if len(header) == width).most_common(1)[0][0]
    code_index = Counter(found[0] for table in tables for cells in body_rows(table)
                         if (found := find_code(cells))).most_common(1)[0][0]
    # "Fill -in Instruction" -> "Fill-in Instruction"
    names = [re.sub(r"(?<=\w) ?- ?(?=\w)", "-", name) or f"Field {number}" for number, name in enumerate(header, start=1)]
    # Codes are the keys of the rows and stand in the first column. A code in the
    # last cell is a row that Docling rotated; only an inner position is real.
    if code_index == len(names) - 1 or code_index >= len(names):
        code_index = 0
    code_name = names[code_index] if not COLUMN_CODE.match(names[code_index]) else "Code"
    rest = [name for index, name in enumerate(names) if index != code_index]
    fields = [code_name, *rest]
    # Two fields with the same name would overwrite each other
    return [name if fields[:index].count(name) == 0 else f"{name} ({fields[:index].count(name) + 1})"
            for index, name in enumerate(fields)]


def leaked_header_text(cell: str, field_name: str) -> str:
    """Text after a field name in a header cell ("Fill-in Instruction 2. Difficulties …" -> "2. Difficulties …")."""
    pattern = r"[\W_]*".join(re.escape(char) for char in letters(field_name))
    match = re.match(rf"^\W*{pattern}\b\s*(.*)$", cell, re.IGNORECASE | re.DOTALL)
    return match[1].strip() if match and pattern else ""


def only_field_names(text: str, fields: list[str]) -> bool:
    """Is the text nothing but field names ("Type" left over from a merged "Column Name Type" cell)?"""
    rest = letters(text)
    names = sorted((letters(name) for name in fields if letters(name)), key=len, reverse=True)
    changed = True
    while rest and changed:
        changed = False
        for name in names:
            if rest.startswith(name):
                rest, changed = rest[len(name):], True
                break
    return not rest


def opening(text: str) -> tuple[str, ...]:
    """The first three words, lower case: how a cell begins."""
    return tuple(word.lower() for word in text.split()[:3])


def move_shifted_starts(columns: list[Column]) -> None:
    """Give text back that Docling shifted to the start of the next row's cell (B_07.01).

    A cell that starts mid-sentence or mid-list continues the column before. It
    is split where a sentence begins like the cells of the other rows of the
    same table begin ("Use this column …", "One of the options …"): those
    openings are read from the table itself, so no phrase list is needed.
    """
    if not columns:
        return
    fields = list(columns[0].values)[1:]
    # Only the field with the most text (the instruction): short fields such as an
    # option hold the end of their own row's instruction, not of the row before
    for name in sorted(fields, key=lambda field: -sum(len(column.values.get(field, "")) for column in columns))[:1]:
        openings = Counter(opening(column.values.get(name, "")) for column in columns
                           if re.match(r"^[A-ZÄÖÜ]", column.values.get(name, "")))
        for previous, column in zip(columns, columns[1:]):
            text = column.values.get(name, "")
            if not CONTINUES_PREVIOUS.match(text):
                continue
            start = next((match for match in SENTENCE_START.finditer(text) if openings[opening(text[match.end():])]), None)
            if start:
                previous.values[name] = join(previous.values.get(name, ""), text[:start.start()].strip())
                previous.pages |= column.pages
                previous.elements |= column.elements
                column.values[name] = text[start.end():].strip()
                note(column.elements, "shifted_text_returned")


def read_columns(tables: list[dict]) -> list[Column]:
    """All column definitions of one column-definition table that may run over several pages."""
    fields = header_fields(tables)
    columns: list[Column] = []

    def add_to_previous(field_name: str, text: str, table: dict) -> bool:
        """Add text to the column before; False if there is none or no text."""
        if not columns or not text:
            return False
        values = columns[-1].values
        if field_name not in values:  # a header that matches no field: the longest field
            field_name = max(list(values)[1:] or list(values), key=lambda name: len(values[name]))
        values[field_name] = join(values[field_name], text)
        columns[-1].pages.add(table["page"])
        columns[-1].elements |= element_positions(table)
        return True

    for table in tables:
        header = table_cells(table["rows"][0])
        # Repair 3: text of the previous column that leaked into a header cell
        for cell in header:
            for name in fields[1:]:
                leaked = leaked_header_text(cell, name)
                if leaked and not only_field_names(leaked, fields) and not FOOTER_JUNK.match(leaked):
                    if add_to_previous(name, leaked, table):
                        note(table, "header_text_returned")
                    break
        header_names = {index: next((name for name in fields if letters(name) and letters(cell).startswith(letters(name))), "")
                        for index, cell in enumerate(header)}

        for cells in body_rows(table):
            found = find_code(cells)
            if found is None:  # repair 3: a row running on from the previous page
                for index, cell in enumerate(cells):
                    if add_to_previous(header_names.get(index, ""), cell, table):
                        note(table, "column_row_over_page_break")
                continue
            index, code, trailing = found  # repair 1: the code in any cell
            values = [cell for position, cell in enumerate(cells) if position != index]
            if trailing:  # repair 2: "B_01.02.0100 Currency"
                values = [trailing, *values]
            values = values + [""] * (len(fields) - 1 - len(values))
            if len(values) > len(fields) - 1:  # more cells than fields: keep the text in the last field
                values = [*values[:len(fields) - 2], join(*values[len(fields) - 2:])]
            columns.append(Column(code, dict(zip(fields, [code, *values])), {table["page"]}, element_positions(table)))
    move_shifted_starts(columns)
    return columns
