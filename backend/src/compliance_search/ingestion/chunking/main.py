"""Chunk every parsed document by hand: out/parsed/ -> out/chunks/.

Run the parser first (ingestion/parsing/main.py). The document metadata comes
from out/metadata/<document_id>.json, written by ingestion/downloading/download_documents.py.
The nightly sync does not use these files: it chunks in memory with
chunkDocuments.

Each article, recital or annex becomes one or more chunks. Long units are split
by build_chunks while preserving their unit type, number and part metadata.
"""
import json
from collections import Counter
from pathlib import Path

from compliance_search.ingestion.chunking.build_chunks import build_chunks
from compliance_search.ingestion.chunking.group_units import group_units
from compliance_search.ingestion.models.chunks import Chunk
from compliance_search.ingestion.run_report import RunStats, print_failure, print_summary, progress
from compliance_search.ingestion.models.sections import SectionLine
from compliance_search.models import ParsedDocument
from compliance_search.ingestion.local_output import CHUNKS_FOLDER, METADATA_FOLDER, PARSED_FOLDER, REPOSITORY_ROOT

OUTPUT_FOLDER = CHUNKS_FOLDER


def read_lines(path: Path) -> list[SectionLine]:
    with path.open(encoding="utf-8") as file:
        return [SectionLine.model_validate_json(row) for row in file]


def save_chunks(document_id: str, chunks: list[Chunk]) -> None:
    """Write <document_id>Chunks.jsonl, one chunk object per row."""
    OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)
    with (OUTPUT_FOLDER / f"{document_id}Chunks.jsonl").open("w", encoding="utf-8") as file:
        for chunk in chunks:
            file.write(chunk.model_dump_json() + "\n")

def chunkDocument(
    document: ParsedDocument,
) -> list[Chunk]:
    """Create chunks for a parsed document."""

    chunks = build_chunks(
        group_units(document.lines),
        document.metadata,
    )

    if not chunks:
        raise ValueError(
            "no articles, recitals or annexes found"
        )

    return chunks

from collections.abc import Iterable


def chunkDocuments(
    documents: Iterable[ParsedDocument],
) -> Iterable[Chunk]:
    """Create chunks for multiple parsed documents."""

    for document in documents:
        yield from chunkDocument(document)

def main() -> None:
    parsed_files = sorted(PARSED_FOLDER.glob("*LinesParsed.jsonl"))
    print(f"Chunking {len(parsed_files)} documents from {PARSED_FOLDER.relative_to(REPOSITORY_ROOT)}")

    # Delete chunks whose parsed file is gone (e.g. parsing failed), so embedding does not use stale chunks
    parsed_ids = {parsed_file.name.removesuffix("LinesParsed.jsonl") for parsed_file in parsed_files}
    for chunks_file in OUTPUT_FOLDER.glob("*Chunks.jsonl"):
        if chunks_file.name.removesuffix("Chunks.jsonl") not in parsed_ids:
            print(f"  deleting stale {chunks_file.name}: no parsed file")
            chunks_file.unlink()

    # A failing document is reported and skipped, the others are still chunked
    run = RunStats(total=len(parsed_files))
    for number, parsed_file in enumerate(parsed_files, start=1):
        document_id = parsed_file.name.removesuffix("LinesParsed.jsonl")
        try:
            metadata = json.loads((METADATA_FOLDER / f"{document_id}.json").read_text(encoding="utf-8"))
            chunks = build_chunks(group_units(read_lines(parsed_file)), metadata)
            if not chunks:
                raise ValueError("no articles, recitals or annexes found")
            save_chunks(document_id, chunks)

            unit_counts = Counter(
                (chunk.unit_type, chunk.label)
                for chunk in chunks
            )
            type_counts = Counter(unit_type for unit_type, _ in unit_counts)
            largest = max(chunks, key=lambda chunk: len(chunk.embedding_text))
            largest_part = f"part-{largest.chunk_part}/{largest.chunk_count}"
            print(f"{progress(run, number)} {document_id}: "
                  f"{type_counts['article']} articles · "
                  f"{type_counts['recital']} recitals · "
                  f"{type_counts['annex']} annexes · "
                  f"{len(chunks)} chunks · "
                  f"largest {largest.label} {largest_part} "
                  f"({len(largest.embedding_text):,} characters)")

        except Exception as exc:
            print_failure(run, number, document_id, exc)
            # Delete the output of an earlier run, so embedding does not use stale chunks
            (OUTPUT_FOLDER / f"{document_id}Chunks.jsonl").unlink(missing_ok=True)

    print_summary(run)
    print(f"Written to {OUTPUT_FOLDER.relative_to(REPOSITORY_ROOT)}")


if __name__ == "__main__":
    main()
