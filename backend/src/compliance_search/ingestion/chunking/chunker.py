"""Chunk one Docling-parsed EU regulation, EBA guideline or BaFin circular: elements -> chunks.

Works for the three EU regulation doc types (regulation, delegated_regulation,
implementing_regulation), consolidated EUR-Lex texts (consolidated), EBA
guidelines (guideline) and BaFin circulars (circular: MaRisk, BAIT, VAIT),
English and German, on the elements of parsing/ (label, page, text, table
rows). metadata["doc_type"] picks the section rules and, for guidelines and
circulars, their own units.

chunk_elements (ingestion) and trace_elements (verification) share the same
three steps in run_chunking. Only verification tracks individual elements.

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
chunks whose text contains it (chunks.py: build_chunks); and the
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
from compliance_search.ingestion.chunking.chunks import DEFAULT_MAX_CHARS, build_chunks
from compliance_search.ingestion.chunking.text.patterns import DEFAULT_DOC_TYPE
from compliance_search.ingestion.chunking.units.draft import POSITION, DraftUnit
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


@dataclass
class ChunkingResult:
    """The outputs of the three steps, also used to explain a document in the viewer."""

    doc_type: DocumentType
    labels: list[tuple[str, str | None]]
    units: list[DraftUnit]
    chunks: list[Chunk]


def chunk_elements(elements: list[dict], metadata: dict, max_chars: int = DEFAULT_MAX_CHARS) -> list[Chunk]:
    """Return one document's chunks in reading order, without collecting a trace."""
    return run_chunking(elements, metadata, max_chars).chunks


def run_chunking(elements: list[dict], metadata: dict, max_chars: int, *,
                chunk_ids_by_element: list[list[str]] | None = None) -> ChunkingResult:
    """Apply the same section, unit and packing rules for ingestion and verification."""
    doc_type = metadata.get("doc_type") or DEFAULT_DOC_TYPE
    if doc_type not in SUPPORTED_DOC_TYPES:
        raise ValueError(f"the Docling regulation chunker does not support doc_type {doc_type!r}")

    # 1. Label each element with its section and any reason for dropping it.
    labels = label_sections(elements, doc_type)
    sections = group_sections(elements, labels)

    # 2. Turn the relevant sections into citable units.
    if doc_type == "guideline":
        units = paragraph_units([sections[name] for name in GUIDELINE_SECTIONS])
    elif doc_type == "circular":
        units = circular_units(sections)
    else:
        units = (recital_units(sections["recitals"])
                 + article_units(sections["enacting_terms"])
                 + annex_units(sections["annex"]))

    # 3. Assign final unit keys and pack each unit into chunks.
    chunks = build_chunks(units, metadata, max_chars, chunk_ids_by_element=chunk_ids_by_element)
    return ChunkingResult(doc_type, labels, units, chunks)


def trace_elements(elements: list[dict], metadata: dict, max_chars: int = DEFAULT_MAX_CHARS) -> PipelineTrace:
    """Record which sections, units, chunks and decisions apply to each input element."""
    positioned = [{**element, POSITION: position} for position, element in enumerate(elements)]
    chunk_ids: list[list[str]] = [[] for _ in elements]
    with recording() as notes:
        result = run_chunking(positioned, metadata, max_chars, chunk_ids_by_element=chunk_ids)

    # Packing resolves duplicate unit keys, so read the keys only after all three steps.
    unit_keys: list[list[str]] = [[] for _ in elements]
    for unit in result.units:
        for position in set().union(*(block.elements for block in unit.blocks)):
            unit_keys[position].append(unit.key)

    rows = []
    for position, element in enumerate(elements):
        section, drop_reason = result.labels[position]
        rows.append(ElementTrace(position, element["page"], element["label"], element["text"], section,
                                 drop_reason, unit_keys[position], chunk_ids[position], notes.get(position, [])))
    return PipelineTrace(result.doc_type, result.chunks, rows)
