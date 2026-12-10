"""Step 2b: the enacting terms -> one unit per article ("Article 3", key article#003).

The grouping headings above the articles, from the top down (the CRR uses all
five levels), go into the `headings` of every article under them:

    PART / TEIL → TITLE / TITEL → CHAPTER / KAPITEL → SECTION / ABSCHNITT
    → Sub-section / Unterabschnitt

A heading and its title can be one element ("CHAPTER I General provisions",
"Article 38 Investment of …") or two (the title in the next element). Tables
inside an article become Markdown table rows of that article (tables.py).

The heading checks here (is_structure_heading …) are also used by chunking/sections.py
to find where the enacting terms start.
"""
import re

from compliance_search.ingestion.chunking.decisions import note
from compliance_search.ingestion.chunking.text.cleaning import clean
from compliance_search.ingestion.chunking.text.patterns import ARTICLE_HEADING, GROUPING_WORD, RECITAL_START
from compliance_search.ingestion.chunking.units.tables import annex_table_rows, table_blocks
from compliance_search.ingestion.chunking.units.draft import DraftUnit, element_positions, text_block

GROUPING_LEVELS = {
    "PART": 0, "TEIL": 0,
    "TITLE": 1, "TITEL": 1,
    "CHAPTER": 2, "KAPITEL": 2,
    "SECTION": 3, "ABSCHNITT": 3,
    "SUB-SECTION": 4, "SUBSECTION": 4, "UNTERABSCHNITT": 4,
}
ORDINALS = ("ONE", "TWO", "THREE", "FOUR", "FIVE", "SIX", "SEVEN", "EIGHT", "NINE", "TEN", "ELEVEN", "TWELVE",
            "THIRTEEN", "FOURTEEN", "FIFTEEN", "SIXTEEN", "SEVENTEEN", "EIGHTEEN", "NINETEEN", "TWENTY")
# "1", "7a", "I", "Ia", "ONE", "SEVEN A" (an inserted PART of the CRR)
GROUPING_NUMBER = r"(?:\d+[a-z]?|[IVXLC]+[a-z]?|(?:" + "|".join(ORDINALS) + r")(?: [A-Z](?=\s|$))?)"
# "CHAPTER I", "PART SEVEN A", "Sub-section 2" on their own
GROUPING_HEADING = re.compile(rf"^{GROUPING_WORD} {GROUPING_NUMBER}$")
# "CHAPTER I General provisions" in one element: the grouping word and number, then the title
GROUPING_WITH_TITLE = re.compile(rf"^({GROUPING_WORD} {GROUPING_NUMBER})\.?\s*[-–—:]?\s+(\S.*)$")
# "Article 38 Investment of the reserve of assets" in one section header (Docling merges them at times)
ARTICLE_WITH_TITLE = re.compile(r"^(?:Article|Artikel) (\d+[a-z]?) ([A-ZÄÖÜ].*)$")


# --- heading checks --------------------------------------------------------------------

def is_structure_heading(element: dict, text: str) -> bool:
    """A standalone article or grouping heading ("Article 1", "TITLE I", "PART ONE", "CHAPTER I General …")."""
    if element["label"] not in ("section_header", "text"):
        return False
    return bool(ARTICLE_HEADING.match(text) or GROUPING_HEADING.match(text) or grouping_with_title(text)
                or element["label"] == "section_header" and article_with_title(text))


def grouping_with_title(text: str) -> re.Match | None:
    """"CHAPTER I General provisions": a heading, not a sentence ("Section 2 of Chapter III applies.")."""
    match = GROUPING_WITH_TITLE.match(text)
    return match if match and len(text) <= 250 and not text.endswith((".", ";", ":", ",")) else None


def article_with_title(text: str) -> re.Match | None:
    """"Article 38 Investment of the reserve of assets" in one heading."""
    match = ARTICLE_WITH_TITLE.match(text)
    return match if match and len(text) <= 200 and not text.endswith((".", ";", ":", ",")) else None


def grouping_level(text: str) -> int:
    """0 for PART, 1 for TITLE … 4 for Sub-section; an unknown word goes below all of them."""
    return GROUPING_LEVELS.get(text.split()[0].upper(), len(set(GROUPING_LEVELS.values())))


def is_grouping_title(element: dict, text: str) -> bool:
    """The title line under "CHAPTER I": a section header, or a short text line Docling did not see as one."""
    if element["label"] == "section_header":
        return True
    return (element["label"] == "text" and 0 < len(text) <= 200 and not text.endswith((".", ";", ":"))
            and not ARTICLE_HEADING.match(text) and not RECITAL_START.match(text))


def is_article_title(element: dict, text: str) -> bool:
    """The title under "Article N": a section header, or a short capitalised text line without end punctuation."""
    if element["label"] == "section_header":
        return True
    return (element["label"] == "text" and 0 < len(text) <= 300 and text[0].isupper()
            and not text.endswith((".", ";", ":", ",")) and not is_structure_heading(element, text))


# --- article units ---------------------------------------------------------------------

def group_tables(elements: list[dict]) -> list[dict]:
    """Tables that follow each other directly (one table over a page break) become one "tables" element."""
    result: list[dict] = []
    for element in elements:
        if element["label"] == "table" and result and result[-1]["label"] == "tables":
            result[-1]["tables"].append(element)
        elif element["label"] == "table":
            result.append({"label": "tables", "text": "", "tables": [element]})
        else:
            result.append(element)
    return result


def article_units(elements: list[dict]) -> list[DraftUnit]:
    """One unit per article; PART / TITLE / CHAPTER / Section / Sub-section headings go into `headings`."""
    units: list[DraftUnit] = []
    groupings: list[tuple[int, str]] = []  # (level, "CHAPTER II – Title")
    expect = None  # "article title" or "grouping title"
    current: DraftUnit | None = None
    for element in group_tables(elements):
        if element["label"] == "tables":  # a table inside an article: Markdown rows under its header
            if current is not None:
                current.blocks.extend(table_blocks(*annex_table_rows(element["tables"])))
            else:
                note(set().union(*(element_positions(table) for table in element["tables"])), "before_first_article")
            expect = None
            continue
        text = clean(element["text"])
        if not text:  # nothing left after cleaning ("▼M9" between "Article 5" and its title): keep expecting
            continue
        is_heading_label = element["label"] in ("section_header", "text")
        with_article_title = element["label"] == "section_header" and article_with_title(text)
        if is_heading_label and ((heading := ARTICLE_HEADING.match(text)) or (heading := with_article_title)):
            number = heading.group(1)
            digits = re.match(r"\d+", number).group(0)
            key = f"{int(digits):03d}{number[len(digits):]}"
            title = heading.group(2) if heading.re is ARTICLE_WITH_TITLE else None
            current = DraftUnit(f"article#{key}", "article", f"Article {number}", title, [name for _, name in groupings])
            units.append(current)
            expect = None if title else "article title"
            continue
        if is_heading_label and (GROUPING_HEADING.match(text) or (with_title := grouping_with_title(text))):
            name = text
            if not GROUPING_HEADING.match(text):  # "CHAPTER I General provisions" in one element
                name = f"{with_title[1]} – {with_title[2]}"
            level = grouping_level(text)
            groupings = [(old, old_name) for old, old_name in groupings if old < level] + [(level, name)]
            current = None  # a grouping heading ends the article
            expect = "grouping title" if name == text else None
            continue
        if expect == "grouping title" and groupings and is_grouping_title(element, text):
            if element["label"] != "section_header":
                note(element, "grouping_title_guessed")
            level, name = groupings[-1]
            groupings[-1] = (level, f"{name} – {text}")
            expect = None
            continue
        if expect == "article title" and current is not None and is_article_title(element, text):
            if element["label"] != "section_header":
                note(element, "article_title_guessed")
            current.title = text
            expect = None
            continue
        expect = None
        if current is not None:
            current.blocks.append(text_block(element))
        else:
            note(element, "before_first_article")
    return units
