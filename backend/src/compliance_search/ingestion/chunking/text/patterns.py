"""Doc types and the text patterns that several chunking files share.

A pattern that only one file needs stands in that file, next to the function
that uses it. Here are only:

- the doc types the chunker supports, and SECTION_RULES: the start phrases of
  the level-1 sections per doc type (sections.py, metadata.py)
- the headings that start a recital, an article or an annex
- a few patterns used by more than one step

English and German.
"""
import re
from dataclasses import dataclass

from compliance_search.ingestion.models.document_types import DocumentType

# --- doc types ------------------------------------------------------------------------

REGULATION_DOC_TYPES: tuple[DocumentType, ...] = ("regulation", "delegated_regulation", "implementing_regulation")
# Every doc type this chunker supports
DOC_TYPES: tuple[DocumentType, ...] = (*REGULATION_DOC_TYPES, "consolidated", "guideline", "circular")
DEFAULT_DOC_TYPE: DocumentType = "implementing_regulation"


# --- level 1: section rules per doc type ---------------------------------------------

@dataclass(frozen=True)
class SectionRules:
    """Text patterns used to detect level-one sections of a document type."""

    enacting_formula: re.Pattern[str]
    final_formula: re.Pattern[str]
    recitals_start: re.Pattern[str]
    citations_start: re.Pattern[str]


SECTION_RULES: dict[DocumentType, SectionRules] = {
    "delegated_regulation": SectionRules(
        enacting_formula=re.compile(
            r"^(HAS ADOPTED THIS REGULATION:|HAT FOLGENDE VERORDNUNG ERLASSEN:)"
        ),
        final_formula=re.compile(
            r"^(This Regulation shall be binding in its entirety"
            r"|Diese Verordnung ist in allen ihren Teilen verbindlich)"
        ),
        recitals_start=re.compile(r"^(Whereas|in Erwägung nachstehender Gründe:)"),
        citations_start=re.compile(
            r"^(THE EUROPEAN COMMISSION,|DIE EUROPÄISCHE KOMMISSION)"
        ),
    ),
    "regulation": SectionRules(
        enacting_formula=re.compile(
            r"^(HAVE ADOPTED THIS REGULATION:|HABEN FOLGENDE VERORDNUNG ERLASSEN:)"
        ),
        # The final formula starts with the binding clause. "Done at …" only
        # follows it, so it is no start phrase. DORA (DE) writes "in allen
        # Teilen", without "ihren".
        final_formula=re.compile(
            r"^(This Regulation shall be binding in its entirety"
            r"|Diese Verordnung ist in allen (?:ihren )?Teilen verbindlich)"
        ),
        recitals_start=re.compile(r"^(Whereas|in Erwägung nachstehender Gründe:)"),
        citations_start=re.compile(
            r"^(THE EUROPEAN PARLIAMENT AND THE COUNCIL OF THE EUROPEAN UNION,|"
            r"DAS EUROPÄISCHE PARLAMENT UND DER RAT DER EUROPÄISCHEN UNION)"
        ),
    ),
}

# Implementing regulations are also Commission acts and use the same phrases
SECTION_RULES["implementing_regulation"] = SECTION_RULES["delegated_regulation"]


# --- level 2: the headings that start a unit -------------------------------------------

# "(12) The ..." or a paragraph that is only "(12)", the same in English and German
RECITAL_START = re.compile(r"^\((\d+)\)(?:\s|$)")

# "Article 3" / "Artikel 3a", standing alone
ARTICLE_HEADING = re.compile(r"^(?:Article|Artikel) (\d+[a-z]?)$")

# "ANNEX I", "ANNEX 1", "ANHANG I" or "ANHANG 1", optionally followed by a title.
# Only in capitals: inside an annex, "Annex I to Directive 2014/65/EU" is a
# reference to another act, not the start of Annex I (32024R2956, Annex II).
ANNEX_START = re.compile(r"^(?:ANNEX|ANHANG)\s+([IVXLCDM]+|\d+)\b")

# The grouping words above articles (units/articles.py); cleaning.py uses it to put
# "SectionII" back to "Section II"
GROUPING_WORD = (r"(?:PART|TEIL|TITLE|TITEL|CHAPTER|KAPITEL|SECTION|Section|ABSCHNITT|Abschnitt"
                 r"|SUB-SECTION|Sub-[Ss]ection|SUBSECTION|Subsection|UNTERABSCHNITT|Unterabschnitt)")


# --- shared by several steps -------------------------------------------------------------

# Docling labels a heading line as section header, caption or text (sections.py, units/annexes.py)
HEADING_LABELS = ("section_header", "caption", "text")
# A footnote "(1) …" (text/cleaning.py, units/tables.py)
FOOTNOTE = re.compile(r"^\(\s*\d+\s*\)\s")
# Running footer leftovers: the language code ("DE") or a page number on its own (sections.py, units/tables.py)
FOOTER_JUNK = re.compile(r"^(?:[A-Z]{2}|\d{1,3})$")
