"""Chunk one Docling-parsed EU regulation, EBA guideline or BaFin circular: elements -> chunks.

Works for the three EU regulation doc types (regulation, delegated_regulation,
implementing_regulation), consolidated EUR-Lex texts (consolidated), EBA
guidelines (guideline) and BaFin circulars (circular: MaRisk, BAIT, VAIT),
English and German, on the elements of parsing/ (label, page, text, table
rows). metadata["doc_type"] picks the section rules and, for guidelines and
circulars, their own units.

chunk_elements runs three steps (trace_elements runs them and records, per
input element, what they did to it; chunk_elements returns only its chunks):

    1. cut the document into level-1 sections     sections.py
       (header, citations, recitals, enacting terms, final formula, annex …)
    2. turn the sections into citable units       units/  (draft.py: Block, DraftUnit)
       a. recitals        -> Recital N            units/recitals.py
       b. enacting terms  -> Article N            units/articles.py
       c. annex           -> Annex …, columns,    units/annexes.py
                             EU templates           + units/tables.py
       d. guidelines: the four numbered sections
                          -> Paragraph N          units/paragraphs.py
       e. circulars: AT / BT parts -> AT 4.3.4    units/circulars.py
                     requirements  -> Chapter N
    3. pack every unit into chunks of at most     chunks.py
       max_chars characters

Every step cleans the element texts with text/cleaning.py first; the patterns
that several steps share are in text/patterns.py. The citable units and their labels
(grader_keys.normalize_article in brackets):

    Recital N                     (recital:N)
    Article N                     (art:N)
    Annex <ROMAN>                 (annex:I …)
    Annex <ROMAN> – X_DD.DD.DDDD  (col:X_DD.DD.DDDD)
    Template EU <CODE>            (tpl:EU-CODE)
    Paragraph N                   (para:N, guidelines)
    AT 4.3.4, BTO 1.2             (AT 4.3.4, MaRisk modules)
    Chapter N                     (ch:N, BAIT and VAIT)

The pipeline trace (trace_elements -> PipelineTrace) has one ElementTrace per
input element: its section and, if step 1 dropped it, why (sections.py:
label_sections); the units whose blocks contain it (Block.elements); the
chunks whose text contains it (chunks.py: build_chunks_with_elements); and the
decisions that fired on it: fallbacks, rules fitted to one document and
heuristic guesses, each named and explained in decisions.py.

Who calls it: chunk_documents.py (by hand and the nightly sync) and
verification/verify_server.py. The document metadata comes from metadata.py
and the document API (chunk_documents.py).
"""
from dataclasses import dataclass

from compliance_search.ingestion.chunking.decisions import recording
from compliance_search.ingestion.chunking.units.annexes import annex_units
from compliance_search.ingestion.chunking.units.articles import article_units
from compliance_search.ingestion.chunking.units.circulars import circular_units
from compliance_search.ingestion.chunking.chunks import DEFAULT_MAX_CHARS, build_chunks_with_elements
from compliance_search.ingestion.chunking.text.patterns import DEFAULT_DOC_TYPE
from compliance_search.ingestion.chunking.units.draft import POSITION
from compliance_search.ingestion.chunking.units.paragraphs import paragraph_units
from compliance_search.ingestion.chunking.units.recitals import recital_units
from compliance_search.ingestion.chunking.sections import GUIDELINE_SECTIONS, group_sections, label_sections
from compliance_search.ingestion.models.document_types import SUPPORTED_DOC_TYPES, DocumentType
from compliance_search.models import Chunk


@dataclass
class ElementTrace:
    """What the three steps did to one input element."""

    position: int  # index in the input list
    page: int | None  # the parser writes None for an element without a page
    label: str  # the Docling label
    text: str  # the raw text, before cleaning
    section: str  # step 1: the level-1 section it fell into ("recitals", "annex", "notice" …)
    drop_reason: str | None  # step 1: why it was dropped ("page footer", "empty after cleaning" …), None if kept
    unit_keys: list[str]  # step 2: the final keys of the units whose blocks contain it
    chunk_ids: list[str]  # step 3: the chunks built from its blocks
    decisions: list[str]  # the rules of decisions.py that fired on it, in the order they fired


@dataclass
class PipelineTrace:
    """The chunks of one document and, for every input element, what the steps did to it.

    A kept element in no unit is fine when it is a heading or a title: those
    become the label, title or headings of a unit, not a block of their own.
    """

    doc_type: DocumentType
    chunks: list[Chunk]  # the same chunks chunk_elements returns
    elements: list[ElementTrace]  # one per input element, in input order


def chunk_elements(elements: list[dict], metadata: dict, max_chars: int = DEFAULT_MAX_CHARS) -> list[Chunk]:
    """All chunks of one EU regulation, consolidated text, EBA guideline or BaFin circular, in document order."""
    return trace_elements(elements, metadata, max_chars).chunks


def trace_elements(elements: list[dict], metadata: dict, max_chars: int = DEFAULT_MAX_CHARS) -> PipelineTrace:
    """Run the three steps and record, for every input element, what each step did to it."""
    doc_type = metadata.get("doc_type") or DEFAULT_DOC_TYPE
    if doc_type not in SUPPORTED_DOC_TYPES:
        raise ValueError(f"the Docling regulation chunker does not support doc_type {doc_type!r}")

    # Every element gets its position, so each block can name the elements it came from.
    # Shallow copies: the caller's elements stay unchanged.
    elements = [{**element, POSITION: position} for position, element in enumerate(elements)]

    # notes: position -> the decisions (decisions.py) that fired on the element in the steps below
    with recording() as notes:
        # 1. Cut the document into level-1 sections; labels has (section, drop reason) per element
        labels = label_sections(elements, doc_type)
        sections = group_sections(elements, labels)

        # 2. Recitals, articles and annexes (guidelines: the numbered paragraphs; circulars: the
        #    modules or chapters) become units; the other sections are skipped
        if doc_type == "guideline":
            units = paragraph_units([sections[name] for name in GUIDELINE_SECTIONS])
        elif doc_type == "circular":
            units = circular_units(sections)
        else:
            units = (recital_units(sections["recitals"])
                     + article_units(sections["enacting_terms"])
                     + annex_units(sections["annex"]))

        # 3. Every unit becomes one or more chunks
        chunks_with_elements = build_chunks_with_elements(units, metadata, max_chars)

    # Which units and chunks each element ended in. Read the unit keys only now:
    # step 3 gives units that share a key their final -2, -3, … suffix.
    unit_keys: list[list[str]] = [[] for _ in elements]
    for unit in units:
        for position in set().union(*(block.elements for block in unit.blocks)):
            unit_keys[position].append(unit.key)
    chunk_ids: list[list[str]] = [[] for _ in elements]
    for chunk, positions in chunks_with_elements:
        for position in positions:
            chunk_ids[position].append(chunk.chunk_id)

    rows = []
    for position, element in enumerate(elements):
        section, drop_reason = labels[position]
        rows.append(ElementTrace(position, element["page"], element["label"], element["text"], section,
                                 drop_reason, unit_keys[position], chunk_ids[position], notes.get(position, [])))
    return PipelineTrace(doc_type, [chunk for chunk, _ in chunks_with_elements], rows)
