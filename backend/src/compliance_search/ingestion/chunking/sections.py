"""Step 1: cut the elements of a document into its level-1 sections.

Regulations (regulation, delegated_regulation, implementing_regulation), with
the start phrases of SECTION_RULES[doc_type] (text/patterns.py):

    header → citations → recitals → enacting_formula → enacting_terms → final_formula → annex

Regulations of the Parliament and Council start their citations with "THE
EUROPEAN PARLIAMENT AND THE COUNCIL …" and "HAVE ADOPTED", Commission acts
(delegated and implementing) with "THE EUROPEAN COMMISSION," and "HAS ADOPTED".
The element right after the enacting formula starts the enacting terms, so a
"CHAPTER I" / "TITLE I" before Article 1 is kept.

Consolidated texts (CRD, CRR, MiCA, AI Act DE …) have no citations, recitals or
enacting formula:

    notice → amendments → enacting_terms → final_formula → annex

The notice on page 1 ("This text is meant purely as a documentation tool …")
and the optional "Amended by:" / "Corrected by:" list are skipped; the enacting
terms start at the first standalone PART / TITLE / CHAPTER / SECTION /
Sub-section or Article heading.

Annexes start at an "ANNEX I" / "ANHANG I" heading after the binding clause.
Only in implementing regulations is everything on a page after the binding
clause annex content without such a heading (32024R3172); in regulations and
delegated regulations those pages are signatures and stay final formula
(32022R2554).

EBA Guidelines (guideline), EN and DE, with the headings of GUIDELINE_STARTS:

    header → contents → executive_summary → background → compliance_reporting
    → subject_scope_definitions → implementation → guidelines → accompanying_documents

A Final Report (EN) wraps the guidelines in an executive summary, a background
with its own numbered paragraphs and the accompanying documents (impact
assessment, consultation feedback); the published guidelines (DE) have only
the four numbered sections "1." to "4.". Each section starts at its heading,
and only forwards: a later "Background" heading inside the guidelines starts
nothing. Only the four numbered sections are chunked (units/paragraphs.py).

BaFin circulars (circular), EN and DE, in one of two shapes (label_circular_sections):

    module circulars (MaRisk):        header → contents → general_part_AT → special_part_BT
    chapter circulars (BAIT, VAIT):   header → contents → preliminary_remarks → requirements

The general part starts at the module heading "AT 1 …", the special part at
"BT 1 …"; the preliminary remarks at "I. Vorbemerkung" / "I. Preliminary
remarks", the requirements at "II. Anforderungen" / "II. Requirements".
Only general_part_AT, special_part_BT and requirements are chunked
(units/circulars.py): the preliminary remarks have no chapter number the
grader could cite. A section header with the same text at the same place on
three or more pages is a running page header ("Bundesanstalt für
Finanzdienstleistungsaufsicht (BaFin)" in RS-05-2023-BA_EN) and is dropped.

Dropped here, in every section: pictures, page headers and footers, footnotes
(Docling "footnote" elements, "( 1 ) …" list items or text outside recitals),
tables of contents (Docling "document_index"), empty or footer-only lines and
the "Whereas:" line before the recitals; in guidelines also a footnote URL that
Docling left as a text line. Only recitals, enacting_terms and annex (the
four guideline sections; in circulars general_part_AT, special_part_BT and
requirements) are chunked (chunker.py); the other sections are skipped.

label_sections gives every element its section and, if it is dropped, the
reason (drop_reason); group_sections groups the kept elements by section.
split_sections does both. The pipeline trace (chunker.py: trace_elements)
keeps the labels.
"""
import re

from compliance_search.ingestion.chunking.decisions import note
from compliance_search.ingestion.chunking.units.annexes import is_annex_heading
from compliance_search.ingestion.chunking.units.articles import is_structure_heading
from compliance_search.ingestion.chunking.units.circulars import module_heading
from compliance_search.ingestion.chunking.text.cleaning import clean
from compliance_search.ingestion.chunking.text.patterns import (
    DEFAULT_DOC_TYPE,
    FOOTER_JUNK,
    FOOTNOTE,
    SECTION_RULES,
)
from compliance_search.ingestion.models.document_types import DocumentType

SECTIONS = ("header", "citations", "recitals", "enacting_formula", "enacting_terms", "final_formula", "annex",
            "notice", "amendments",
            # guidelines (label_guideline_sections)
            "contents", "executive_summary", "background", "compliance_reporting", "subject_scope_definitions",
            "implementation", "guidelines", "accompanying_documents",
            # circulars (label_circular_sections)
            "general_part_AT", "special_part_BT", "preliminary_remarks", "requirements")
# Only here do the pages after the binding clause belong to the annexes without an "ANNEX" heading
IMPLICIT_ANNEX_DOC_TYPES = ("implementing_regulation",)
SKIPPED_LABELS = {"picture", "footnote", "page_header", "page_footer", "document_index"}
# Signature line, used only when the binding clause is missing
SIGNATURE = re.compile(r"^(?:Done at|Geschehen zu|Brüssel, den)\b")
# The list of amending and correcting acts at the start of a consolidated text
AMENDMENTS_START = re.compile(r"^(?:Amended by|Corrected by|Geändert durch|Berichtigt durch)\s*:")
# Docling's superscript "( 1 )", never a real "(1)"
SPACED_FOOTNOTE = re.compile(r"^\(\s+\d+\s+\)\s")

# --- guidelines ---
# The sections of an EBA guideline in document order, each with its heading (EN, DE). The
# four numbered sections are the same in every EBA guideline; the topic after "4. Guidelines"
# changes ("on outsourcing arrangements"), so only the first word is matched.
GUIDELINE_STARTS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("contents", re.compile(r"^(?:Contents|Table of contents|Inhalt(?:sverzeichnis)?)$", re.IGNORECASE)),
    ("executive_summary", re.compile(r"^(?:Executive summary|Zusammenfassung)$", re.IGNORECASE)),
    ("background", re.compile(r"^(?:Background(?:\s+and\s+rationale)?|Hintergrund(?:\s+und\s+Begründung)?)$",
                              re.IGNORECASE)),
    ("compliance_reporting", re.compile(r"^1\.\s+(?:Compliance and reporting|Einhaltung (?:der Leitlinien )?und Melde)")),
    ("subject_scope_definitions", re.compile(r"^2\.\s+(?:Subject matter|Gegenstand)\b")),
    ("implementation", re.compile(r"^3\.\s+(?:Implementation|Umsetzung)\b")),
    ("guidelines", re.compile(r"^4\.\s+(?:Guidelines|Leitlinien)\b")),
    ("accompanying_documents", re.compile(r"^5\.\s+(?:Accompanying documents|Begleit(?:ende )?[Dd]okumente)\b")),
)
GUIDELINE_ORDER = ("header", *(name for name, _ in GUIDELINE_STARTS))
# The sections that hold the numbered guideline paragraphs (units/paragraphs.py)
GUIDELINE_SECTIONS = ("compliance_reporting", "subject_scope_definitions", "implementation", "guidelines")
# Any further numbered level-1 heading after the guidelines ("5. Annexes", "5. Anhang")
NEXT_NUMBERED_SECTION = re.compile(r"^5\.\s+[A-ZÄÖÜ]")
# A line of a table of contents ends with its page number: "Executive summary 4", "Background ....... 6"
CONTENTS_LINE = re.compile(r"(?:\.{3,}|…|\s)\s*\d{1,3}$")
# A footnote that is nothing but a link; Docling labels some as text instead of footnote
BARE_URL = re.compile(r"^(?:https?://|www\.)\S+$")

# --- circulars ---
# The chapter circulars (BAIT, VAIT): "I. Vorbemerkung" and "II. Anforderungen", EN and DE
PRELIMINARY_REMARKS_START = re.compile(r"^I\.\s+(?:Preliminary remarks|Vorbemerkung(?:en)?)\b", re.IGNORECASE)
REQUIREMENTS_START = re.compile(r"^II\.\s+(?:Requirements|Anforderungen)\b", re.IGNORECASE)
CIRCULAR_CONTENTS = GUIDELINE_STARTS[0][1]
# The module circulars (MaRisk): the general part starts at module AT 1, the special part at BT 1
GENERAL_PART_MODULE = ("AT", "1")
SPECIAL_PART_MODULE = ("BT", "1")
# A running page header: the same section header at the same place on this many pages
REPEATED_HEADER_PAGES = 3


def split_sections(elements: list[dict], doc_type: DocumentType = DEFAULT_DOC_TYPE) -> dict[str, list[dict]]:
    """The kept elements of the document, grouped by their level-1 section."""
    return group_sections(elements, label_sections(elements, doc_type))


def group_sections(elements: list[dict], labels: list[tuple[str, str | None]]) -> dict[str, list[dict]]:
    """The kept elements grouped by section, with the labels of label_sections (one per element)."""
    sections: dict[str, list[dict]] = {name: [] for name in SECTIONS}
    for element, (section, dropped) in zip(elements, labels):
        if dropped is None:
            sections[section].append(element)
    return sections


def label_sections(elements: list[dict], doc_type: DocumentType = DEFAULT_DOC_TYPE) -> list[tuple[str, str | None]]:
    """(section, drop reason or None) for every element, in input order.

    Regulations follow the rules of text/patterns.py (SECTION_RULES): the
    element after the enacting formula starts the enacting terms (often
    "CHAPTER I" or "TITLE I", not "Article 1"). Without an enacting formula
    the first article or grouping heading does. After the binding clause an
    annex starts at an "ANNEX" heading; in implementing regulations also at
    the first element on a later page. Consolidated texts: see
    label_consolidated_sections.
    """
    if doc_type == "consolidated":
        return label_consolidated_sections(elements)
    if doc_type == "guideline":
        return label_guideline_sections(elements)
    if doc_type == "circular":
        return label_circular_sections(elements)
    rules = SECTION_RULES[doc_type]
    implicit_annex = doc_type in IMPLICIT_ANNEX_DOC_TYPES
    texts = [clean(element["text"]) for element in elements]
    binding = next((index for index, text in enumerate(texts) if rules.final_formula.match(text)), None)
    if binding is None:
        binding = next((index for index, text in enumerate(texts) if SIGNATURE.match(text)), None)
        if binding is not None:
            note(elements[binding], "signature_as_binding_clause")
    final_page = elements[binding]["page"] if binding is not None else None

    labels: list[tuple[str, str | None]] = []
    section = "header"
    for index, (element, text) in enumerate(zip(elements, texts)):
        if section != "annex":
            if section == "header" and rules.citations_start.match(text):
                section = "citations"
            elif section in ("header", "citations") and rules.recitals_start.match(text):
                section = "recitals"
                labels.append((section, "introduces the recitals"))  # "Whereas:" is no recital
                continue
            elif section in ("header", "citations", "recitals") and rules.enacting_formula.match(text):
                section = "enacting_formula"
            elif section == "enacting_formula" or (
                    section in ("header", "citations", "recitals")
                    and is_structure_heading(element, text)):
                # the line after the formula; without a formula the first heading
                if section == "enacting_formula":
                    note(element, "enacting_terms_after_formula")
                else:
                    note(element, "enacting_terms_without_formula")
                section = "enacting_terms"
            if binding is not None and index >= binding and section != "annex":
                section = "final_formula"
            if section == "final_formula":
                if is_annex_heading(element, text):
                    section = "annex"
                elif implicit_annex and element["page"] > final_page:
                    section = "annex"  # implementing regulations only: the pages after the signature
                    note(element, "implicit_annex")
        labels.append((section, drop_reason(element, text, section)))
    return labels


def label_consolidated_sections(elements: list[dict]) -> list[tuple[str, str | None]]:
    """(section, drop reason or None) for every element of a consolidated text.

    The sections: notice, amendments, enacting_terms, final_formula, annex. The
    notice runs from page 1 to the "Amended by:" / "Corrected by:" list
    (amendments, optional). Only a standalone article or grouping heading
    starts the enacting terms, never a mention inside the notice or the list.
    The binding clause starts the final formula; an "ANNEX" heading the annexes.
    """
    final_formula = SECTION_RULES["regulation"].final_formula
    labels: list[tuple[str, str | None]] = []
    section = "notice"
    for element in elements:
        text = clean(element["text"])
        if section in ("notice", "amendments"):
            if section == "notice" and AMENDMENTS_START.match(text):
                section = "amendments"
            elif is_structure_heading(element, text):
                section = "enacting_terms"
        elif section != "annex":
            if is_annex_heading(element, text):
                section = "annex"
            elif section == "enacting_terms" and final_formula.match(text):
                section = "final_formula"
            elif section == "final_formula" and is_structure_heading(element, text):
                section = "enacting_terms"  # the clause was quoted inside the act, the articles go on
                note(element, "binding_clause_quoted")
        labels.append((section, drop_reason(element, text, section)))
    return labels


def label_guideline_sections(elements: list[dict]) -> list[tuple[str, str | None]]:
    """(section, drop reason or None) for every element of an EBA guideline (EN or DE).

    A section starts at its heading (GUIDELINE_STARTS), a section header or a
    text line that is no line of a table of contents; sections only go
    forwards. After the guidelines, any section header "5. …" starts the
    accompanying documents, also when its wording is not the expected one.
    A text line that is nothing but a URL is a footnote Docling did not label.
    """
    labels: list[tuple[str, str | None]] = []
    section = "header"
    for element in elements:
        text = clean(element["text"])
        if element["label"] in ("section_header", "text", "title") and text and not CONTENTS_LINE.search(text):
            current = GUIDELINE_ORDER.index(section)
            for name, pattern in GUIDELINE_STARTS:
                if GUIDELINE_ORDER.index(name) > current and pattern.match(text):
                    section = name
                    break
            else:
                if (section == "guidelines" and element["label"] == "section_header"
                        and NEXT_NUMBERED_SECTION.match(text)):
                    section = "accompanying_documents"
                    note(element, "guideline_end_by_number")
        reason = drop_reason(element, text, section)
        if reason is None and element["label"] in ("text", "list_item") and BARE_URL.match(text):
            note(element, "footnote_url_dropped")
            reason = "footnote (a bare URL)"
        labels.append((section, reason))
    return labels


def label_circular_sections(elements: list[dict]) -> list[tuple[str, str | None]]:
    """(section, drop reason or None) for every element of a BaFin circular (EN or DE).

    A section starts at a section header, title or text line that is no line of
    a table of contents. Module circulars: the module heading AT 1 starts the
    general part, BT 1 the special part. Chapter circulars: "I. …" the
    preliminary remarks, "II. …" the requirements. Sections only go forwards,
    and a document never switches from one shape to the other. Running page
    headers (repeated_page_headers) are dropped.
    """
    repeated = repeated_page_headers(elements)
    labels: list[tuple[str, str | None]] = []
    section = "header"
    for position, element in enumerate(elements):
        text = clean(element["text"])
        if element["label"] in ("section_header", "text", "title") and text and not CONTENTS_LINE.search(text):
            module = module_heading(element, text)
            if section == "header" and CIRCULAR_CONTENTS.match(text):
                section = "contents"
            elif section in ("header", "contents") and module and module[:2] == GENERAL_PART_MODULE:
                section = "general_part_AT"
            elif section == "general_part_AT" and module and module[:2] == SPECIAL_PART_MODULE:
                section = "special_part_BT"
            elif section in ("header", "contents") and PRELIMINARY_REMARKS_START.match(text):
                section = "preliminary_remarks"
            elif section in ("header", "contents", "preliminary_remarks") and REQUIREMENTS_START.match(text):
                section = "requirements"
        reason = drop_reason(element, text, section)
        if reason is None and position in repeated:
            note(element, "repeated_page_header_dropped")
            reason = "running page header (repeated on every page)"
        labels.append((section, reason))
    return labels


def repeated_page_headers(elements: list[dict]) -> set[int]:
    """Positions of the section headers whose text stands at the same place on REPEATED_HEADER_PAGES or more pages.

    The place is the top edge of the bounding box, rounded to a point, so a
    sub-heading that recurs in the text ("Taking ESG risks into account" on
    three pages of RS-05-2023-BA_EN) stays. Elements without a bounding box
    are compared by their text only.
    """
    places: dict[int, tuple[str, int | None]] = {}  # position -> (text, top edge)
    pages: dict[tuple[str, int | None], set[int]] = {}
    for position, element in enumerate(elements):
        if element["label"] != "section_header":
            continue
        bbox = element.get("bbox") or {}
        places[position] = (clean(element["text"]), round(bbox["t"]) if "t" in bbox else None)
        pages.setdefault(places[position], set()).add(element["page"])
    return {position for position, place in places.items()
            if place[0] and len(pages[place]) >= REPEATED_HEADER_PAGES}


def drop_reason(element: dict, text: str, section: str) -> str | None:
    """Why the element is dropped, or None if it is kept.

    Dropped: pictures, page headers and footers and footnotes by their Docling
    label, footnotes recognised by their text, and text lines with nothing left
    after cleaning or nothing but footer junk. Tables are always kept.
    """
    if element["label"] in SKIPPED_LABELS:
        return element["label"].replace("_", " ")  # "picture", "footnote", "page header", "document index" …
    if is_footnote(element, section):
        note(element, "footnote_by_text")
        return "footnote (by its text)"
    if element["label"] == "table":
        return None
    if not text:
        return "empty after cleaning"
    if FOOTER_JUNK.match(text):
        note(element, "footer_leftover")
        return "footer leftover"
    return None


def is_footnote(element: dict, section: str = "") -> bool:
    """Docling footnotes, and footnotes it labels as list items or text ("( 1 ) OJ L …")."""
    if element["label"] == "footnote":
        return True
    if element["label"] not in ("list_item", "text") or (element.get("marker") or "").strip():
        return False
    text = element["text"]
    if SPACED_FOOTNOTE.match(text):
        return True
    # "(1) …" without a marker is a footnote outside recitals and articles, where it numbers paragraphs
    return element["label"] == "list_item" and section not in ("recitals", "enacting_terms") and bool(FOOTNOTE.match(text))
