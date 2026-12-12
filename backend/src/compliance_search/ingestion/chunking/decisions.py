"""The decisions of the chunker worth checking by eye, and where they fired.

Each entry of DECISIONS is a rule that decides something a person might decide
differently: a fallback when the expected text is missing, a rule fitted to
one document, or a guess by heuristics or a threshold. The kinds:

    fallback    the expected text is missing; the chunker carries on with a guess
    fitted      written for one document; another document may need another rule
    heuristic   a guess from the shape of the text (length, capitals, punctuation)
    repair      fixes a Docling mistake; can misfire on a table that is fine

Where a rule fires, the code calls note(element or positions, name). While
chunker.py: trace_elements runs, recording() collects these notes per input
element, and the pipeline trace and the verify viewer show them. Outside a
recording note() does nothing, so the chunks never depend on it.
"""
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

from compliance_search.ingestion.chunking.units.draft import POSITION


@dataclass(frozen=True)
class Decision:
    kind: str  # fallback, fitted, heuristic or repair
    step: str  # where it lives: "1 sections", "2 recitals" …
    text: str  # what it does, and what can go wrong with a new document


DECISIONS: dict[str, Decision] = {
    # --- step 1: sections.py ---
    "enacting_terms_after_formula": Decision(
        "heuristic", "1 sections",
        "The element right after the enacting formula starts the enacting terms, whatever it is "
        "(often CHAPTER I or TITLE I). A stray line after the formula would start them too."),
    "enacting_terms_without_formula": Decision(
        "fallback", "1 sections",
        "No enacting formula (\"HAS ADOPTED …\") was found: the first article or grouping heading "
        "starts the enacting terms."),
    "signature_as_binding_clause": Decision(
        "fallback", "1 sections",
        "No binding clause (\"This Regulation shall be binding …\") was found: the signature line "
        "\"Done at …\" starts the final formula instead."),
    "implicit_annex": Decision(
        "fitted", "1 sections",
        "Implementing regulations only (32024R3172): the first element on a page after the binding "
        "clause starts the annexes, without an ANNEX heading. Other doc types keep those pages as final formula."),
    "binding_clause_quoted": Decision(
        "heuristic", "1 sections",
        "Consolidated texts: a heading after the binding clause means the clause was quoted inside "
        "the act, so the enacting terms go on."),
    "footer_leftover": Decision(
        "heuristic", "1 sections",
        "A line with nothing but a 1–3 digit number or two capital letters is dropped as a page "
        "number or language code. Also drops list numbers that stand alone (32024R3172, p. 113)."),
    "footnote_by_text": Decision(
        "heuristic", "1 sections",
        "A list item or text line that looks like a footnote (\"( 1 ) OJ L …\", or \"(1) …\" outside "
        "recitals and articles) is dropped although Docling did not label it a footnote."),
    "guideline_end_by_number": Decision(
        "fallback", "1 sections",
        "Guidelines: a section header \"5. …\" after section 4 ends the guidelines although its wording is "
        "not \"Accompanying documents\" / \"Begleitdokumente\". A misread heading \"5. …\" inside section 4 "
        "would cut off the paragraphs after it."),
    "footnote_url_dropped": Decision(
        "heuristic", "1 sections",
        "Guidelines: a text or list line that is nothing but a URL is a footnote Docling did not label "
        "(EBA-GL-2019-02_DE, p. 37) and is dropped. A link that really stands alone in a paragraph is lost."),
    "repeated_page_header_dropped": Decision(
        "heuristic", "1 sections",
        "Circulars: a section header with the same text at the same place on three or more pages is a running "
        "page header (\"Bundesanstalt für Finanzdienstleistungsaufsicht (BaFin)\", RS-05-2023-BA_EN) and is "
        "dropped. A real heading repeated at the same height on three pages would be lost too."),
    # --- step 2a: units/recitals.py ---
    "before_first_recital": Decision(
        "fallback", "2 recitals",
        "Text in the recitals section before the first numbered recital belongs to no recital and is lost."),
    # --- step 2b: units/articles.py ---
    "before_first_article": Decision(
        "fallback", "2 articles",
        "Text in the enacting terms before the first article, or between a grouping heading and the "
        "next article, belongs to no article and is lost."),
    "article_title_guessed": Decision(
        "heuristic", "2 articles",
        "A short capitalised text line without end punctuation right after \"Article N\" is taken as "
        "the article title, although Docling did not label it a heading."),
    "grouping_title_guessed": Decision(
        "heuristic", "2 articles",
        "A short text line right after \"CHAPTER I\" (or PART, TITLE …) is taken as its title, "
        "although Docling did not label it a heading."),
    # --- step 2c: units/annexes.py ---
    "caption_moved_before_table": Decision(
        "fitted", "2 annexes",
        "32024R3172: a caption that Docling emits after a table but that stands above it on the page "
        "is moved in front of the table."),
    "annex_without_heading": Decision(
        "fitted", "2 annexes",
        "32024R3172: content before the first ANNEX heading is put into Annex I."),
    "annex_title_from_next_line": Decision(
        "heuristic", "2 annexes",
        "The section header right after an ANNEX, PART or Section heading is taken as its title."),
    "contents_list": Decision(
        "heuristic", "2 annexes",
        "Three or more headings in a row with only short lines between them are a list of contents: "
        "they stay text and start no unit."),
    "capital_heading": Decision(
        "heuristic", "2 annexes",
        "An all-capital section header of two words or more (\"TEMPLATE-SPECIFIC INSTRUCTIONS\") "
        "starts a new context in the annex, like a PART."),
    "template_heading_as_text": Decision(
        "heuristic", "2 annexes",
        "An EU template heading with no content before the next heading was a list entry: it stays "
        "text of the unit around it instead of starting a template."),
    "column_table": Decision(
        "heuristic", "2 annexes",
        "At least half of the rows start with a column code and no code repeats: every row becomes a "
        "unit of its own (Annex I – B_05.01.0090) instead of a Markdown table."),
    # --- step 2d: units/paragraphs.py (guidelines) ---
    "before_first_paragraph": Decision(
        "fallback", "2 paragraphs",
        "Guidelines: text before the first numbered paragraph, or between a heading and the next "
        "paragraph, belongs to no paragraph and is lost."),
    "paragraph_number_not_increasing": Decision(
        "heuristic", "2 paragraphs",
        "Guidelines: a line that starts like a paragraph (\"3. …\") but whose number is not higher than "
        "the paragraph before is a numbered list inside that paragraph, not a new paragraph."),
    "stray_header_as_text": Decision(
        "repair", "2 paragraphs",
        "Guidelines: an unnumbered section header followed by a text that starts in lower case "
        "(\"Function\" + \"means any processes …\", EBA-GL-2019-02_EN p. 20) is a defined term inside the "
        "paragraph: both are joined into one line of the paragraph instead of starting a heading."),
    "definition_table": Decision(
        "heuristic", "2 paragraphs",
        "Guidelines: a table whose first row is already text (a cell with a sentence), not a header, is "
        "read row by row; a two-column one as a list of definitions (\"Term: definition\"). A real "
        "header with a long sentence in it would become a row of its own."),
    "footnote_reference_dropped": Decision(
        "heuristic", "2 paragraphs",
        "Guidelines: a number at the end of a defined term (\"Critical or important function 28\") is a "
        "footnote reference and is removed. A term that really ends in a number would lose it."),
    # --- step 2e: units/circulars.py ---
    "layout_table_flattened": Decision(
        "repair", "2 circulars",
        "Circulars: a table without a header row is the two-column layout of requirement and explanation: "
        "each cell becomes a paragraph, a number cell (\"4.5.\") goes in front of the next cell and a cell "
        "repeated in the next column is kept once. A real table without a header row loses its columns."),
    "module_heading_as_text": Decision(
        "repair", "2 circulars",
        "Module circulars: a text line \"BTO 1.3 Anforderungen an …\" that Docling did not label a heading "
        "starts a module (RS-06-2024-BA_DE, p. 38). A prose line that starts with a module code and a "
        "capitalised word but no sentence end would start one too."),
    "module_group_text": Decision(
        "heuristic", "2 circulars",
        "Module circulars: the text under a group heading without number (\"BTO Anforderungen an die "
        "Aufbau- und Ablauforganisation\") belongs to the module above it (BT 1, key module#BT_1_BTO), "
        "since the grader cannot cite BTO without a number."),
    "before_first_module": Decision(
        "fallback", "2 circulars",
        "Module circulars: text before the first module heading belongs to no module and is lost."),
    "chapter_title_from_heading": Decision(
        "heuristic", "2 circulars",
        "Chapter circulars: the last unnumbered heading without end punctuation before the first paragraph "
        "\"N.1.\" of a chapter is taken as the chapter title (\"IT-Strategie\")."),
    "chapter_without_title": Decision(
        "fallback", "2 circulars",
        "Chapter circulars: a new chapter number started without a heading before it; the chapter has no title."),
    "heading_inside_chapter": Decision(
        "heuristic", "2 circulars",
        "Chapter circulars: an unnumbered heading followed by a paragraph of the same chapter (or by nothing) is "
        "no chapter title: it stays text of the current chapter."),
    "text_before_chapter_kept_in_previous": Decision(
        "heuristic", "2 circulars",
        "Chapter circulars: text between a chapter title and the chapter's first paragraph continues the "
        "chapter before (explanations that Docling read after the next heading, BAIT p. 16). A real "
        "introduction of the new chapter would land in the wrong chapter."),
    "repealed_chapter_heading": Decision(
        "heuristic", "2 circulars",
        "Chapter circulars: a heading \"[aufgehoben]\" / \"[Repealed]\" marks a repealed chapter; it starts "
        "nothing and belongs to no chapter."),
    "before_first_chapter": Decision(
        "fallback", "2 circulars",
        "Chapter circulars: text in the requirements before the first numbered paragraph belongs to no "
        "chapter and is lost."),
    # --- tables: units/tables.py ---
    "table_row_over_page_break": Decision(
        "repair", "2 tables",
        "The first row of a table on a later page has an empty first cell: it is joined with the last "
        "row of the page before."),
    "table_footnote_row_dropped": Decision(
        "repair", "2 tables",
        "A table row with the same footnote text in every cell is dropped."),
    "column_row_over_page_break": Decision(
        "repair", "2 tables",
        "Column table: a row without a column code continues the column before (page break)."),
    "header_text_returned": Decision(
        "repair", "2 tables",
        "Column table: text after a field name in a repeated header cell goes back to the column before."),
    "shifted_text_returned": Decision(
        "repair", "2 tables",
        "Column table: a cell that starts mid-sentence gives its first sentences back to the column "
        "before (B_07.01)."),
    # --- step 3: chunks.py ---
    "duplicate_key_renamed": Decision(
        "fallback", "3 chunks",
        "Two units got the same key: the later one gets -2, -3 … So its chunk id depends on the order "
        "of the units and can change between versions of a document."),
    "block_cut": Decision(
        "heuristic", "3 chunks",
        "A long paragraph or table row was split, preferably at a sentence boundary. "
        "Each new piece repeats up to 400 characters, at most half the preceding piece."),
}

# position -> names of the decisions that fired on that element, while recording() runs
_notes: ContextVar[dict[int, list[str]] | None] = ContextVar("chunking_decision_notes", default=None)


def note(where: dict | Iterable[int], name: str) -> None:
    """Record that decision `name` fired on an element (a dict) or on elements (their positions)."""
    notes = _notes.get()
    if notes is None:
        return
    if name not in DECISIONS:
        raise KeyError(f"unknown chunking decision {name!r}: add it to DECISIONS")
    positions = ([where[POSITION]] if POSITION in where else []) if isinstance(where, dict) else where
    for position in positions:
        names = notes.setdefault(position, [])
        if name not in names:
            names.append(name)


@contextmanager
def recording() -> Iterator[dict[int, list[str]]]:
    """Collect the notes of the chunking steps run inside the with block: position -> decision names."""
    notes: dict[int, list[str]] = {}
    token = _notes.set(notes)
    try:
        yield notes
    finally:
        _notes.reset(token)
