"""Text cleaning: one Docling text as one clean line of plain text.

Used by every step (sections, recitals, articles, annexes, tables, metadata):
every element text goes through clean() before a pattern is matched on it.

Removed: soft hyphens, OJ / ABl. running headers, spaced footnote references
"( 1 )", hyphens broken at a line end, letter spacing ("C H A P T E R I"), and
in consolidated texts the amendment markers (▼B, ▼M17, ►C2 … ◄), the running
header "02023R1114 — EN — 09.01.2024 — 001.003 — 13" and the "_____" lines
that stand for deleted text. Bullets that the PDF draws with a symbol font
(private-use glyphs such as U+F0A1 in the BAIT and VAIT) become "- ".
"""
import re

from compliance_search.ingestion.chunking.text.patterns import FOOTNOTE, GROUPING_WORD

# Docling's superscript "( 1 )": with spaces, a real "(1)" has none
FOOTNOTE_REFERENCE = re.compile(r"\s?\( \d+ \)")
# Running header of the Official Journal (EN, DE), left in table cells
PAGE_HEADER = re.compile(r"\s*\b(?:OJ|ABl\.) L,? \d{1,2}\.\d{1,2}\.\d{4}\b")
# Amendment markers of consolidated texts: "▼B", "▼M17", "►C2", "►A1" open a passage, "◄" closes it
AMENDMENT_MARKER = re.compile(r"[▼►][A-Z]{1,2}\d{0,3}\b\s*")
CLOSING_MARKER = re.compile(r"\s*◄")
STRAY_MARKER = re.compile(r"[▼►◄]")
# Running header of a consolidated text: "02023R1114 — EN — 09.01.2024 — 001.003 — 13"
CONSOLIDATED_HEADER = re.compile(
    r"\s*\b0\d{4}[A-Z]\d{4}\s+[—–-]\s+[A-Z]{2}\s+[—–-]\s+\d{2}\.\d{2}\.\d{4}"
    r"(?:\s+[—–-]\s+\d{3}\.\d{3})?(?:\s+[—–-]\s+\d+\b)?"
)
# A line of underscores stands for text that a later act deleted
DELETED = re.compile(r"^_{3,}$")
# "C H A P T E R I" / "K A P I T E L I": the letters of a heading word spread out by the PDF
SPACED_WORDS = ("PART", "TEIL", "TITLE", "TITEL", "CHAPTER", "KAPITEL", "SECTION", "ABSCHNITT", "ANNEX", "ANHANG")
LETTER_SPACED = re.compile(r"^(" + "|".join(" ".join(word) for word in SPACED_WORDS) + r")(?= )")
# Mixed-case letter spacing ("S e c t i o n 1", "G e n e r a l p r i n c i p l e s", CRR): four
# lower-case letters in a row, each on its own. The parser restores the word gaps from the PDF;
# what is left here is joined to "Section 1", "Generalprinciples".
LOWER_CASE_RUN = re.compile(r"(?:(?<!\S)[a-zäöüß] ){3}[a-zäöüß](?!\S)")
# "third- party" -> "third-party", but "pre- and post-" / "Zwischen- oder Abschluss" stays
BROKEN_HYPHEN = re.compile(r"(?<=[a-zäöüß])- (?!(?:and|or|to|und|oder|bis)\b)(?=[a-zäöüß])")
# Bullets of the Symbol and Wingdings fonts, which the PDF text keeps as private-use characters
SYMBOL_BULLET = re.compile(r"[\uf0a1\uf0a7\uf0a8\uf0b7\uf0d8]\s*")
# Points that Docling merged into one list item: "…; (m) …; (n) …"
MERGED_POINTS = re.compile(r";\s+(?=\([a-z]{1,4}\)\s)")


def clean(text: str) -> str:
    """One line of plain text: soft hyphens, amendment markers, page headers, "_____" lines
    (deleted text), letter spacing and broken hyphens removed, symbol-font bullets as "- "."""
    # Docling can turn a line break after a soft hyphen into a space inside a word.
    text = re.sub(r"\u00ad\s*", "", text)
    text = AMENDMENT_MARKER.sub("", text)
    text = CLOSING_MARKER.sub("", text)
    text = STRAY_MARKER.sub("", text)
    text = SYMBOL_BULLET.sub("- ", text)
    text = CONSOLIDATED_HEADER.sub("", text)
    text = LETTER_SPACED.sub(lambda match: match[1].replace(" ", ""), text.lstrip())
    text = PAGE_HEADER.sub("", text)
    if not FOOTNOTE.match(text):  # keep the number of a footnote itself, so it can be recognised
        text = FOOTNOTE_REFERENCE.sub("", text)
    text = re.sub(r"\s+", " ", text).strip()
    if DELETED.match(text):
        return ""
    return BROKEN_HYPHEN.sub("-", despaced(text))


def despaced(text: str) -> str:
    """A letter-spaced text joined again, numbers kept apart: "S u b - S e c t i o n 1" -> "Sub-Section 1"."""
    tokens = text.split()
    if len(tokens) < 4 or sum(len(token) == 1 for token in tokens) < 0.8 * len(tokens) or not LOWER_CASE_RUN.search(text):
        return text
    joined = re.sub(r"(?<=\S) (?=\S)", "", text)
    joined = re.sub(r"(?<=[A-Za-zäöüß])(?=\d)|(?<=\d)(?=[A-Za-zäöüß])", " ", joined)
    # "SectionII" -> "Section II"
    return re.sub(rf"^({GROUPING_WORD})(?=(?:[IVXLC]+|\d+[a-z]?)$)", r"\1 ", joined)


def paragraph(element: dict) -> str:
    """The text of a text or list element, with its paragraph number or point letter in front."""
    text = clean(element["text"])
    marker = (element.get("marker") or "").strip()
    if marker and not text.startswith(marker):
        text = f"{marker} {text}"
    return MERGED_POINTS.sub(";\n", text)
