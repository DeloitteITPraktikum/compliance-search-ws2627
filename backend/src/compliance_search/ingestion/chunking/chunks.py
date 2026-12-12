"""Step 3: units -> chunks of at most max_chars characters.

build_chunks, per unit:

    1. the context line: document title | headings | label – title   context_line
    2. pack the blocks into parts that fit the rest of the budget   pack
       (a block that alone is too long is cut at sentence           split_text
       boundaries, with an overlap between the pieces)
    3. one Chunk per part: text = the rendered blocks,              render
       embedding_text = context line + text

Units that share a key get -2, -3, … first (unique_keys), so every chunk_id
is unique: <document id>#<unit key>#part-001.

build_chunks_with_elements does the same and also returns, per chunk, the
positions of the input elements in its blocks (Block.elements); the pipeline
trace (chunker.py: trace_elements) uses it. The Chunk model stays as it is.
"""
import hashlib
from collections import Counter

from compliance_search.ingestion.chunking.decisions import note
from compliance_search.ingestion.chunking.units.draft import Block, DraftUnit
from compliance_search.models import Chunk

# Bump when the chunking rules change, so cached embeddings are rebuilt
CHUNKER_VERSION = "4"
DEFAULT_MAX_CHARS = 4000
DEFAULT_OVERLAP_CHARS = 400


def build_chunks(units: list[DraftUnit], metadata: dict, max_chars: int = DEFAULT_MAX_CHARS) -> list[Chunk]:
    """The chunks of all units that have text, in order. metadata gives the document fields of every chunk."""
    return [chunk for chunk, _ in build_chunks_with_elements(units, metadata, max_chars)]


def build_chunks_with_elements(units: list[DraftUnit], metadata: dict,
                               max_chars: int = DEFAULT_MAX_CHARS) -> list[tuple[Chunk, set[int]]]:
    """Like build_chunks, but every chunk comes with the positions of the input elements in its blocks.

    Gives the units their final keys (unique_keys) on the way, so read unit.key only after this.
    """
    units = [unit for unit in units if unit.blocks]
    unique_keys(units)
    chunks = []
    for unit in units:
        context = context_line(metadata, unit)
        limit = max_chars - len(context) - 1
        if limit <= 0:
            raise ValueError(f"{unit.label}: the context line already uses the complete character budget")
        parts = pack(unit.blocks, limit)
        for number, blocks in enumerate(parts, start=1):
            text = render(blocks)
            embedding_text = f"{context}\n{text}"
            pages = set().union(*(block.pages for block in blocks))
            elements = set().union(*(block.elements for block in blocks))
            chunk = Chunk(
                chunk_id=f"{metadata['id']}#{unit.key}#part-{number:03d}",
                document_id=metadata["id"],
                family_id=metadata["family_id"],
                version=metadata["version_date"],
                language=metadata["language"],
                doc_type=metadata["doc_type"],
                unit_type=unit.unit_type,
                label=unit.label,
                chunk_part=number,
                chunk_count=len(parts),
                title=unit.title,
                headings=list(unit.headings),
                page_start=min(pages),
                page_end=max(pages),
                text=text,
                embedding_text=embedding_text,
                chunker_version=CHUNKER_VERSION,
                text_hash=hashlib.sha256(embedding_text.encode("utf-8")).hexdigest(),
            )
            chunks.append((chunk, elements))
    return chunks


def unique_keys(units: list[DraftUnit]) -> None:
    """Give units that share a key the suffixes -2, -3, …, so every chunk_id is unique."""
    seen: Counter[str] = Counter()
    for unit in units:
        seen[unit.key] += 1
        if seen[unit.key] > 1:
            key = f"{unit.key}-{seen[unit.key]}"
            while key in seen:
                seen[unit.key] += 1
                key = f"{unit.key}-{seen[unit.key]}"
            seen[key] += 1
            note(set().union(*(block.elements for block in unit.blocks)), "duplicate_key_renamed")
            unit.key = key


def context_line(metadata: dict, unit: DraftUnit) -> str:
    """The first line of embedding_text: "Regulation (EU) 2022/2554 | CHAPTER II – … | Article 5 – Title"."""
    heading = f"{unit.label} – {unit.title}" if unit.title else unit.label
    if unit.headings and unit.title == unit.headings[-1]:
        heading = unit.label
    return " | ".join([metadata["title"], *unit.headings, heading])


def pack(blocks: list[Block], limit: int) -> list[list[Block]]:
    """Group blocks into parts whose rendered text fits ``limit`` characters.

    A block that alone is too long is cut at sentence boundaries; a table row
    cut this way keeps the table header in every piece, and every piece keeps
    the pages and element positions of the block.
    """
    parts: list[list[Block]] = []
    current: list[Block] = []
    for block in blocks:
        if len(render([block])) > limit:
            if current:
                parts.append(current)
                current = []
            header_chars = len(block.table_header) + 1 if block.table_header else 0
            note(block.elements, "block_cut")
            for piece in split_text(block.text, limit - header_chars, DEFAULT_OVERLAP_CHARS):
                parts.append([Block(piece, block.pages, block.table_header, block.elements)])
            continue
        if current and len(render(current + [block])) > limit:
            parts.append(current)
            current = []
        current.append(block)
    if current:
        parts.append(current)
    return parts


def render(blocks: list[Block]) -> str:
    """Paragraphs separated by a blank line; table rows under their header."""
    lines = []
    previous = None
    for block in blocks:
        if block.table_header and previous is not None and previous.table_header == block.table_header:
            lines.append("\n" + block.text)
        elif block.table_header:
            lines.append(("\n\n" if lines else "") + block.table_header + "\n" + block.text)
        else:
            lines.append(("\n\n" if lines else "") + block.text)
        previous = block
    return "".join(lines)


# --- cutting one block that is too long ---------------------------------------------------

def split_text(text: str, max_chars: int, overlap_chars: int) -> list[str]:
    """Split text by size while preferring sentence and whitespace boundaries; neighbouring pieces overlap."""
    parts: list[str] = []
    start = 0
    while start < len(text):
        end = find_split_position(text, start, max_chars)
        part = text[start:end].strip()
        if part:
            parts.append(part)
        if end >= len(text):
            break

        next_start = max(start + 1, end - overlap_chars)
        while next_start < len(text) and text[next_start].isspace():
            next_start += 1
        start = next_start
    return parts


def find_split_position(text: str, start: int, limit: int) -> int:
    """Find a natural split position at or before ``start + limit``."""
    end = min(start + limit, len(text))
    if end == len(text):
        return end

    candidate = text.rfind(" ", start, end)
    sentence_candidate = max(
        text.rfind(". ", start, end),
        text.rfind("! ", start, end),
        text.rfind("? ", start, end),
    )
    if sentence_candidate >= start + limit // 2:
        return sentence_candidate + 1
    if candidate >= start + limit // 2:
        return candidate
    return end
