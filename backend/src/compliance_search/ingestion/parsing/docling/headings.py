"""Two repairs for headings that Docling gets wrong (steps 3 and 4 of parser.py).

1. Headings misread as page headers: a structural heading at the very top of a
   page ("ANNEX II", "SECTION 3") lands in Docling's page header layer and would
   be lost. rescued_headings brings it back, insert_rescued puts it in place.

2. Letter-spaced headings: some regulations (the CRR) set section titles
   letter-spaced ("G e n e r a l p r i n c i p l e s"). Docling loses the wider
   gaps between the words. respace_letter_spaced takes them from pypdf's text.

Both repairs share what a structural heading looks like (the patterns below).
"""
import re
from pathlib import Path

from docling_core.types.doc import ContentLayer, DoclingDocument
from pypdf import PdfReader

from compliance_search.ingestion.parsing.docling.elements import item_element

# --- What a structural heading looks like ------------------------------------

ORDINALS = ("ONE", "TWO", "THREE", "FOUR", "FIVE", "SIX", "SEVEN", "EIGHT", "NINE", "TEN", "ELEVEN", "TWELVE",
            "THIRTEEN", "FOURTEEN", "FIFTEEN", "SIXTEEN", "SEVENTEEN", "EIGHTEEN", "NINETEEN", "TWENTY")
HEADING_WORD = (r"(?:ANNEX|ANHANG|PART|TEIL|TITLE|TITEL|CHAPTER|KAPITEL|SECTION|Section|ABSCHNITT|Abschnitt"
                r"|SUB-SECTION|Sub-[Ss]ection|SUBSECTION|Subsection|UNTERABSCHNITT|Unterabschnitt|Article|Artikel)")
# A structural heading on its own: "ANNEX II", "PART SEVEN A", "CHAPTER III", "SECTION 3", "Sub-section 2", "Article 5"
STRUCTURAL_HEADING = re.compile(
    rf"^{HEADING_WORD}\s+(?:[IVXLCDM]+[a-z]?|\d+[a-z]?|(?:{'|'.join(ORDINALS)})(?: [A-Z])?)$"
)
# Amendment markers of consolidated texts in front of a heading: "▼M9 CHAPTER IV", "►B"
LEADING_MARKERS = re.compile(r"^(?:[▼►][A-Z]{1,2}\d{0,3}\b\s*)+")

# Four lower-case letters in a row, each on its own: "e c t i"
LOWER_CASE_RUN = re.compile(r"(?:(?<!\S)[a-zäöüß] ){3}[a-zäöüß](?!\S)")


# --- Repair 1: headings misread as page headers ------------------------------

def rescued_headings(doc: DoclingDocument) -> list[dict]:
    """Structural headings that Docling took for a running page header.

    A heading at the very top of a page ("ANNEX II", "SECTION 3" in
    32024R1689) lands in the furniture layer and would be lost. Only texts
    that are exactly such a heading come back, as section headers, also with
    an amendment marker in front ("▼M9 PART SEVEN A") or letter-spaced
    ("S e c t i o n 1").
    """
    rescued = []
    for item, _level in doc.iterate_items(included_content_layers={ContentLayer.FURNITURE}):
        text = heading_text(getattr(item, "text", "") or "")
        if item.label.value == "page_header" and STRUCTURAL_HEADING.match(text):
            element = item_element(doc, item)
            rescued.append({**element, "label": "section_header", "text": text, "rescued_from": "page_header"})
    return rescued


def insert_rescued(elements: list[dict], rescued: list[dict]) -> list[dict]:
    """Put each rescued heading before the first body element of its page that lies below it."""
    result = list(elements)
    for heading in rescued:
        position = next(
            (index for index, element in enumerate(result)
             if element["page"] is not None and heading["page"] is not None
             and (element["page"] > heading["page"]
                  or element["page"] == heading["page"] and top(element) < top(heading))),
            len(result),
        )
        result.insert(position, heading)
    return result


def heading_text(text: str) -> str:
    """The text as a structural heading would read: without amendment markers and letter spacing."""
    return despaced(LEADING_MARKERS.sub("", text.strip()))


def top(element: dict) -> float:
    """How high the element starts on its page, larger is higher (PDF coordinates)."""
    bbox = element.get("bbox") or {}
    if bbox.get("coord_origin", "BOTTOMLEFT") == "BOTTOMLEFT":
        return bbox.get("t", 0.0)
    return -bbox.get("t", 0.0)


# --- Repair 2: letter-spaced headings ----------------------------------------

def respace_letter_spaced(elements: list[dict], pdf_path: Path) -> list[dict]:
    """Give letter-spaced headings their word gaps back.

    The CRR sets section titles letter-spaced ("G e n e r a l p r i n c i p l e s");
    Docling's text keeps one space between every letter and loses the wider
    gaps between words. pypdf's layout text of the same page still has them.
    Elements whose letters are not found there keep Docling's text.
    """
    reader = None
    pages: dict[int, list[str]] = {}
    for element in elements:
        text = LEADING_MARKERS.sub("", element["text"].strip())
        if element["label"] not in ("section_header", "text") or not element["page"] or not is_letter_spaced(text):
            continue
        reader = reader or PdfReader(pdf_path)
        if element["page"] not in pages:
            pages[element["page"]] = layout_words(reader, element["page"])
        fixed = matching_words(pages[element["page"]], text.replace(" ", ""))
        if fixed:
            element["text"] = fixed
    return elements


def is_letter_spaced(text: str) -> bool:
    """"S e c t i o n 1", "G e n e r a l p r i n c i p l e s": a heading set with spaces between its letters."""
    tokens = text.split()
    return (len(tokens) >= 4 and sum(len(token) == 1 for token in tokens) >= 0.8 * len(tokens)
            and bool(LOWER_CASE_RUN.search(text)))  # "1 2 3 4" or "A B C D" in a table is no heading


def despaced(text: str) -> str:
    """Letters of a letter-spaced text joined again, numbers kept apart ("S e c t i o n 1" -> "Section 1")."""
    if not is_letter_spaced(text):
        return text
    joined = re.sub(r"(?<=\S) (?=\S)", "", text)
    return re.sub(r"(?<=[A-Za-z])(?=\d)|(?<=\d)(?=[A-Za-z])", " ", joined)


def layout_words(reader: PdfReader, page_number: int) -> list[str]:
    """The words of a page in pypdf's layout mode, which keeps the gaps of letter-spaced text.

    "G e n e r a l   p r i n c i p l e s" (two or more spaces between words)
    gives "General" and "principles".
    """
    try:
        text = reader.pages[page_number - 1].extract_text(extraction_mode="layout")
    except Exception:  # noqa: BLE001 - a page pypdf cannot lay out keeps Docling's text
        return []
    return [word.replace(" ", "") for line in text.splitlines()
            for word in re.split(r"\s{2,}", line.strip()) if word.strip()]


def matching_words(words: list[str], target: str) -> str | None:
    """The run of words whose letters are exactly ``target`` (its letters without spaces), joined by spaces."""
    for start in range(len(words)):
        length = 0
        for end in range(start, len(words)):
            length += len(words[end])
            if length >= len(target):
                if "".join(words[start:end + 1]) == target:
                    return " ".join(words[start:end + 1])
                break
    return None
