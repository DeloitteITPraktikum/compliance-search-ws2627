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
"""
import hashlib
from collections import Counter

from compliance_search.backend_config import (
    CHUNK_MAX_CHARS,
    CHUNK_OVERLAP_CHARS,
    CHUNKER_VERSION,
)
from compliance_search.ingestion.chunking.decisions import note
from compliance_search.ingestion.chunking.units.draft import Block, DraftUnit
from compliance_search.models import Chunk

# Bump when the chunking rules change, so cached embeddings are rebuilt
DEFAULT_MAX_CHARS = CHUNK_MAX_CHARS
DEFAULT_OVERLAP_CHARS = CHUNK_OVERLAP_CHARS


def build_chunks(units: list[DraftUnit], metadata: dict, max_chars: int = DEFAULT_MAX_CHARS, *,
                 chunk_ids_by_element: list[list[str]] | None = None) -> list[Chunk]:
    """Assign final unit keys and return chunks in document order.

    The verification viewer supplies a list per input element to collect its chunk IDs.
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
            chunks.append(chunk)
            if chunk_ids_by_element is not None:
                for position in set().union(*(block.elements for block in blocks)):
                    chunk_ids_by_element[position].append(chunk.chunk_id)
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


def block_prefix(block: Block, previous: Block | None) -> str:
    """The separator and any table header needed before this block in the same chunk."""
    if block.table_header and previous is not None and previous.table_header == block.table_header:
        return "\n"
    separator = "\n\n" if previous is not None else ""
    return separator + block.table_header + "\n" if block.table_header else separator


def pack(blocks: list[Block], limit: int) -> list[list[Block]]:
    """Group blocks into parts whose rendered text fits ``limit`` characters.

    A block that alone is too long is cut at sentence boundaries; a table row
    cut this way keeps the table header in every piece, and every piece keeps
    the pages and element positions of the block.
    """
    parts: list[list[Block]] = []
    current: list[Block] = []
    used = 0
    for block in blocks:
        prefix = block_prefix(block, current[-1] if current else None)
        if current and used + len(prefix) + len(block.text) > limit:
            parts.append(current)
            current = []
            used = 0
            # A row starting a new chunk needs its table header again.
            prefix = block_prefix(block, None)

        text_limit = limit - len(prefix)
        if len(block.text) > text_limit:
            if text_limit <= 0:
                raise ValueError(f"Page {min(block.pages)}: table header leaves no room for row text "
                                 f"({len(prefix)} characters required, {limit} available)")
            note(block.elements, "block_cut")
            for piece in split_text(block.text, text_limit, DEFAULT_OVERLAP_CHARS):
                parts.append([Block(piece, block.pages, block.table_header, block.elements)])
            continue
        current.append(block)
        used += len(prefix) + len(block.text)
    if current:
        parts.append(current)
    return parts


def render(blocks: list[Block]) -> str:
    """Paragraphs separated by a blank line; table rows under their header."""
    pieces = []
    previous = None
    for block in blocks:
        pieces.extend((block_prefix(block, previous), block.text))
        previous = block
    return "".join(pieces)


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

        # A long header or an early sentence break can leave a piece shorter than the usual overlap.
        overlap = min(overlap_chars, len(part) // 2)
        next_start = max(start + 1, end - overlap)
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
