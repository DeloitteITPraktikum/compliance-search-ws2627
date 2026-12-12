"""Chunk Docling-parsed documents: elements -> chunks.

The nightly sync calls chunkDocument for each PDF that needs indexing
(ingestion/sync/update_chunks.py). Run by hand, main() reads every
out/parsed/docling/<doc_type>/<id>/elements.jsonl (written by parsing/main.py)
and writes out/chunks/<id>Chunks.jsonl. The document metadata comes from
out/metadata/<id>.json (written by ingestion/downloading/download.py) if it exists,
otherwise from the document header.

Each recital, article, annex, guideline paragraph, circular module and chapter
unit becomes one or more chunks
(chunker.py: chunk_elements, which describes the steps).

    uv run --project backend python -m compliance_search.ingestion.chunking.main
"""
import json
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

from compliance_search.ingestion.chunking.chunker import chunk_elements
from compliance_search.ingestion.chunking.metadata import infer_metadata
from compliance_search.ingestion.local_output import (
    CHUNKS_FOLDER,
    METADATA_FOLDER,
    PARSED_FOLDER,
    REPOSITORY_ROOT,
)
from compliance_search.ingestion.models.documents import ParsedDocument
from compliance_search.models import Chunk
from compliance_search.ingestion.run_report import (
    RunStats,
    print_failure,
    print_summary,
    progress,
)

PARSED_DOCLING_FOLDER = PARSED_FOLDER / "docling"  # <doc_type>/<id>/elements.jsonl, written by parsing/main.py
OUTPUT_FOLDER = CHUNKS_FOLDER


def document_metadata(document_id: str, elements: list[dict], metadata: dict) -> dict:
    """The metadata from the header of the document, overridden by the given (API) metadata."""
    inferred = infer_metadata(document_id, elements, metadata.get("doc_type"))
    return {**inferred, **{key: value for key, value in metadata.items() if value is not None}}


def chunkDocument(document: ParsedDocument) -> list[Chunk]:
    """Create chunks for a parsed document."""
    document_id = document.metadata.get("id", "")
    metadata = document_metadata(document_id, document.elements, document.metadata)
    chunks = chunk_elements(document.elements, metadata)
    if not chunks:
        raise ValueError("no recitals, articles, annexes, guideline paragraphs or circular modules/chapters found")
    return chunks


def chunkDocuments(documents: Iterable[ParsedDocument]) -> Iterable[Chunk]:
    """Create chunks for multiple parsed documents."""
    for document in documents:
        yield from chunkDocument(document)


def chunks_path(document_id: str) -> Path:
    return OUTPUT_FOLDER / f"{document_id}Chunks.jsonl"


def read_elements(path: Path) -> list[dict]:
    """The elements of an elements.jsonl, one JSON object per line."""
    with path.open(encoding="utf-8") as file:
        return [json.loads(row) for row in file if row.strip()]


def save_chunks(path: Path, chunks: list[Chunk]) -> None:
    """Write the chunks to path, one JSON object per line."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        for chunk in chunks:
            file.write(chunk.model_dump_json() + "\n")


def read_metadata(document_id: str, doc_type: str) -> dict:
    """out/metadata/<id>.json if ingestion/downloading/download.py wrote it, else only the doc type from the folder."""
    path = METADATA_FOLDER / f"{document_id}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"id": document_id, "doc_type": doc_type}


def main() -> None:
    parsed_files = sorted(PARSED_DOCLING_FOLDER.glob("*/*/elements.jsonl"))
    print(f"Chunking {len(parsed_files)} documents from {PARSED_DOCLING_FOLDER.relative_to(REPOSITORY_ROOT)}")

    # Delete chunks whose parsed file is gone (e.g. parsing failed), so embedding does not use stale chunks
    parsed_ids = {parsed_file.parent.name for parsed_file in parsed_files}
    for chunks_file in OUTPUT_FOLDER.glob("*Chunks.jsonl"):
        if chunks_file.name.removesuffix("Chunks.jsonl") not in parsed_ids:
            print(f"  deleting stale {chunks_file.name}: no parsed file")
            chunks_file.unlink()

    # A failing document is reported and skipped, the others are still chunked
    run = RunStats(total=len(parsed_files))
    for number, parsed_file in enumerate(parsed_files, start=1):
        document_id = parsed_file.parent.name
        doc_type = parsed_file.parent.parent.name
        try:
            elements = read_elements(parsed_file)
            parsed = ParsedDocument(metadata=read_metadata(document_id, doc_type), elements=elements)
            chunks = chunkDocument(parsed)
            save_chunks(chunks_path(document_id), chunks)

            type_counts = Counter(chunk.unit_type for chunk in chunks if chunk.chunk_part == 1)
            largest = max(chunks, key=lambda chunk: len(chunk.embedding_text))
            print(f"{progress(run, number)} {document_id}: "
                  f"{type_counts['article']} articles · "
                  f"{type_counts['recital']} recitals · "
                  f"{type_counts['annex']} annex units · "
                  f"{type_counts['paragraph']} paragraphs · "
                  f"{type_counts['module']} modules · "
                  f"{type_counts['chapter']} chapters · "
                  f"{len(chunks)} chunks · "
                  f"largest {largest.label} part-{largest.chunk_part}/{largest.chunk_count} "
                  f"({len(largest.embedding_text):,} characters)")
        except Exception as exc:  # noqa: BLE001 - report the document and go on with the next one
            print_failure(run, number, document_id, exc)
            # Delete the output of an earlier run, so embedding does not use stale chunks
            chunks_path(document_id).unlink(missing_ok=True)

    print_summary(run)
    print(f"Written to {OUTPUT_FOLDER.relative_to(REPOSITORY_ROOT)}")


if __name__ == "__main__":
    main()
