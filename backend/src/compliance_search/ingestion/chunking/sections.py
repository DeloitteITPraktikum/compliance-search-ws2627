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

Dropped here, in every section: pictures, page headers and footers, footnotes
(Docling "footnote" elements, "( 1 ) …" list items or text outside recitals),
empty or footer-only lines and the "Whereas:" line before the recitals. Only
recitals, enacting_terms and annex are chunked (chunker.py); the other
sections are skipped.

label_sections gives every element its section and, if it is dropped, the
reason (drop_reason); group_sections groups the kept elements by section.
split_sections does both. The pipeline trace (chunker.py: trace_elements)
keeps the labels.
"""
import re

from compliance_search.ingestion.chunking.decisions import note
from compliance_search.ingestion.chunking.units.annexes import is_annex_heading
from compliance_search.ingestion.chunking.units.articles import is_structure_heading
from compliance_search.ingestion.chunking.text.cleaning import clean
from compliance_search.ingestion.chunking.text.patterns import (
    DEFAULT_DOC_TYPE,
    FOOTER_JUNK,
    FOOTNOTE,
    SECTION_RULES,
)
from compliance_search.ingestion.models.document_types import DocumentType

SECTIONS = ("header", "citations", "recitals", "enacting_formula", "enacting_terms", "final_formula", "annex",
            "notice", "amendments")
# Only here do the pages after the binding clause belong to the annexes without an "ANNEX" heading
IMPLICIT_ANNEX_DOC_TYPES = ("implementing_regulation",)
SKIPPED_LABELS = {"picture", "footnote", "page_header", "page_footer"}
# Signature line, used only when the binding clause is missing
SIGNATURE = re.compile(r"^(?:Done at|Geschehen zu|Brüssel, den)\b")
# The list of amending and correcting acts at the start of a consolidated text
AMENDMENTS_START = re.compile(r"^(?:Amended by|Corrected by|Geändert durch|Berichtigt durch)\s*:")
# Docling's superscript "( 1 )", never a real "(1)"
SPACED_FOOTNOTE = re.compile(r"^\(\s+\d+\s+\)\s")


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


def drop_reason(element: dict, text: str, section: str) -> str | None:
    """Why the element is dropped, or None if it is kept.

    Dropped: pictures, page headers and footers and footnotes by their Docling
    label, footnotes recognised by their text, and text lines with nothing left
    after cleaning or nothing but footer junk. Tables are always kept.
    """
    if element["label"] in SKIPPED_LABELS:
        return element["label"].replace("_", " ")  # "picture", "footnote", "page header", "page footer"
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
