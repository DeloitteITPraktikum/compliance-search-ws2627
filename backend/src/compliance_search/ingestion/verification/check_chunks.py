"""Check the chunk files in out/chunks/ before they are embedded and stored.

Run it after chunking/chunk_documents.py, from the backend folder:

    .venv/bin/python -m compliance_search.ingestion.verification.check_chunks

It prints for every document how many units of each type it has and its
largest chunk, then every problem it found. If there is a problem, or no
chunk file at all, it exits with code 1, so it can also run in CI.

A problem is:
1. a chunk_id that appears twice: store_chunks.py upserts on chunk_id, so one
   chunk would silently overwrite the other in the database,
2. a label the grader cannot read: keys.normalize_article returns None, so
   the chunk can never count as a hit,
3. a soft hyphen (U+00AD) or an amendment marker (▼ ► ◄) left in the text,
4. an empty text.
"""
import sys
from collections import Counter
from pathlib import Path

from compliance_search.ingestion.grader_keys import normalize_article
from compliance_search.ingestion.local_output import CHUNKS_FOLDER, REPOSITORY_ROOT
from compliance_search.models import Chunk

# Characters that must not survive parsing and chunking
LEFTOVER_CHARACTERS = {
    "\u00ad": "soft hyphen",
    "▼": "amendment marker ▼",
    "►": "amendment marker ►",
    "◄": "amendment marker ◄",
}


def read_chunks(path: Path) -> list[Chunk]:
    with path.open(encoding="utf-8") as file:
        return [Chunk.model_validate_json(row) for row in file]


def find_problems(chunks: list[Chunk]) -> list[str]:
    """Return one readable message per problem, in the order of the chunks."""
    problems = []
    seen_ids = set()
    for chunk in chunks:
        if chunk.chunk_id in seen_ids:
            problems.append(f"{chunk.chunk_id}: chunk_id appears twice")
        seen_ids.add(chunk.chunk_id)

        if normalize_article(chunk.family_id, chunk.label) is None:
            problems.append(f"{chunk.chunk_id}: the grader cannot read the label {chunk.label!r}")

        for character, name in LEFTOVER_CHARACTERS.items():
            if character in chunk.embedding_text:
                problems.append(f"{chunk.chunk_id}: {name} left in the text")

        if not chunk.text.strip():
            problems.append(f"{chunk.chunk_id}: empty text")
    return problems


def print_document(document_id: str, chunks: list[Chunk]) -> None:
    """One line: chunks, units per type and the largest chunk of one document."""
    units = {(chunk.unit_type, chunk.label) for chunk in chunks}
    units_per_type = Counter(unit_type for unit_type, _ in units)
    largest = max(chunks, key=lambda chunk: len(chunk.embedding_text))
    print(f"  {document_id}: {len(chunks)} chunks · "
          + " · ".join(f"{count} {unit_type}" for unit_type, count in sorted(units_per_type.items()))
          + f" · largest {largest.label} part-{largest.chunk_part}/{largest.chunk_count}"
          f" ({len(largest.embedding_text):,} characters)")


def main() -> None:
    chunk_files = sorted(CHUNKS_FOLDER.glob("*Chunks.jsonl"))
    print(f"Checking {len(chunk_files)} chunk files in {CHUNKS_FOLDER.relative_to(REPOSITORY_ROOT)}")
    if not chunk_files:
        print("No chunk files found. Run python -m compliance_search.ingestion.chunking.chunk_documents first.")
        sys.exit(1)

    all_chunks = []
    for chunk_file in chunk_files:
        chunks = read_chunks(chunk_file)
        if not chunks:
            print(f"  {chunk_file.name}: no chunks")
            continue
        print_document(chunk_file.name.removesuffix("Chunks.jsonl"), chunks)
        all_chunks.extend(chunks)

    # Checked over all files together, so a chunk_id repeated in two files is found too
    problems = find_problems(all_chunks)
    if not problems:
        print(f"\nNo problems in {len(all_chunks):,} chunks.")
        return
    print(f"\n{len(problems)} problems:")
    for problem in problems:
        print(f"  {problem}")
    sys.exit(1)


if __name__ == "__main__":
    main()
