"""Split long legal units into embedding-sized parts.

The parser and ``group_units`` keep one logical unit per article, recital or
annex. This module splits only the text of units that would exceed the target
embedding length. The returned parts retain the source unit's metadata so that
citations can still point to the original legal unit.
"""
from dataclasses import dataclass

from compliance_search.processing.chunking.group_units import Unit


DEFAULT_MAX_CHARS = 4000
DEFAULT_OVERLAP_CHARS = 400

@dataclass(frozen=True)
class UnitPart:
    """One embedding-sized part of an original :class:`Unit`."""

    source: Unit
    text: str
    part: int
    part_count: int

    @property
    def unit_type(self) -> str:
        return self.source.unit_type

    @property
    def number(self) -> str:
        return self.source.number

    @property
    def headings(self) -> list[str]:
        return self.source.headings

    @property
    def title(self) -> str | None:
        return self.source.title

    @property
    def pages(self) -> list[int]:
        return self.source.pages


def _find_split_position(text: str, start: int, limit: int) -> int:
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


def _split_text(text: str, max_chars: int, overlap_chars: int) -> list[str]:
    """Split text by size while preferring sentence and whitespace boundaries."""
    parts: list[str] = []
    start = 0
    while start < len(text):
        end = _find_split_position(text, start, max_chars)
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


def split_unit(
    unit: Unit,
    context_prefix: str = "",
    max_chars: int = DEFAULT_MAX_CHARS,
    overlap_chars: int = DEFAULT_OVERLAP_CHARS,
) -> list[UnitPart]:
    """Split a unit into parts whose final embedding text fits ``max_chars``.

    ``context_prefix`` is the text that will be placed before the unit text in
    ``embedding_text``. Its characters count towards the limit. The function uses
    sentence and whitespace boundaries where possible. Overlap is copied from
    the preceding part to preserve context between neighboring parts.

    Character limits are an approximation of the model's token limit. A
    model-specific tokenizer can replace this later without changing the
    returned metadata.
    """
    if max_chars <= 0:
        raise ValueError("max_chars must be positive")
    if overlap_chars < 0:
        raise ValueError("overlap_chars must not be negative")
    if overlap_chars >= max_chars:
        raise ValueError("overlap_chars must be smaller than max_chars")

    context_chars = len(context_prefix) + (1 if context_prefix else 0)
    content_limit = max_chars - context_chars
    if content_limit <= 0:
        raise ValueError("context_prefix already uses the complete character budget")

    text = unit.text.strip()
    if not text:
        return [UnitPart(source=unit, text="", part=1, part_count=1)]

    if context_chars + len(text) <= max_chars:
        return [UnitPart(source=unit, text=text, part=1, part_count=1)]

    parts = _split_text(text, content_limit, min(overlap_chars, content_limit - 1))

    part_count = len(parts)
    return [
        UnitPart(source=unit, text=part_text, part=index, part_count=part_count)
        for index, part_text in enumerate(parts, start=1)
    ]
