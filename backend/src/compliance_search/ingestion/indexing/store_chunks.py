"""Update searchable chunks and embeddings in Supabase.

The nightly pipeline supplies chunks in memory. The local command reads
out/chunks/ and writes to the same live table. See ingestion/README.md.
"""
import json
import os
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import requests

from compliance_search.clients.clients_config import load_database_api_settings
from compliance_search.clients.openai.embedding_api import create_embeddings
from compliance_search.clients.openai.general_openai_api import create_openai_client
from compliance_search.clients.rest.database_api import (
    create_database_session,
    delete_table_row,
    insert_table_row,
    load_all_rows,
)
from compliance_search.ingestion.local_output import CHUNKS_FOLDER, REPOSITORY_ROOT
from compliance_search.models import Chunk

CHUNKS_TABLE = os.environ.get("chunks_test", "chunks")
DOCUMENTS_TABLE = "documents"
ACTIVE = "active"


def update_all_chunks(
    session: requests.Session,
    supabaseUrl: str,
    embeddingClient: Any,
    chunks: Iterable[Chunk],
) -> dict[str, int]:
    """Remove inactive documents' chunks and update active documents one by one.

    Return document and chunk counts. Failed database updates are reported
    in documents_failed so the caller can flag the run after processing.
    """
    statuses = load_document_statuses(session, supabaseUrl)
    stored = load_stored_chunks(session, supabaseUrl)
    report = {
        "documents_updated": 0,
        "documents_unchanged": 0,
        "documents_removed": 0,
        "documents_failed": 0,
        "chunks_stored": 0,
        "chunks_removed": 0,
    }

    # 1. Documents that are deleted, superseded or repealed lose all their chunks.
    storedDocumentIds = {row["document_id"] for row in stored.values()}
    for documentId in sorted(storedDocumentIds):
        if statuses.get(documentId) == ACTIVE:
            continue
        try:
            delete_table_row(session, supabaseUrl, CHUNKS_TABLE, "document_id", documentId)
            removedChunks = sum(1 for row in stored.values() if row["document_id"] == documentId)
            report["documents_removed"] += 1
            report["chunks_removed"] += removedChunks
            print(f"{documentId}: no longer active ({statuses.get(documentId)}), removed {removedChunks} chunks")
        except Exception as error:
            report["documents_failed"] += 1
            print(f"ERROR: could not remove the chunks of {documentId}: {error}")

    # 2. Active documents are updated one by one.
    for documentId, documentChunks in group_by_document(chunks).items():
        if statuses.get(documentId) != ACTIVE:
            print(f"{documentId}: skipped, not active in the table documents")
            continue
        try:
            result = update_document(session, supabaseUrl, embeddingClient, documentId, documentChunks, stored)
        except Exception as error:
            report["documents_failed"] += 1
            print(f"ERROR: could not update {documentId}: {error}")
            continue
        if result["stored"] or result["removed"]:
            report["documents_updated"] += 1
            report["chunks_stored"] += result["stored"]
            report["chunks_removed"] += result["removed"]
            print(f"{documentId}: stored {result['stored']}, removed {result['removed']} chunks")
        else:
            report["documents_unchanged"] += 1

    return report


def update_document(
    session: requests.Session,
    supabaseUrl: str,
    embeddingClient: Any,
    documentId: str,
    chunks: list[Chunk],
    stored: dict[str, dict[str, str]],
) -> dict[str, int]:
    """Bring the stored chunks of one document in line with its new chunks.

    Compute all embeddings before writing any rows for this document. If an
    upsert fails, earlier writes may remain, but stale rows are only deleted
    after every upsert succeeds.
    """
    toStore = select_chunks_to_store(chunks, stored)
    stale = find_stale_chunk_ids(documentId, chunks, stored)

    embeddings = create_embeddings(embeddingClient, [chunk.embedding_text for chunk in toStore])
    for chunk, embedding in zip(toStore, embeddings, strict=True):
        insert_table_row(
            session, supabaseUrl, CHUNKS_TABLE, build_row(chunk, embedding), conflictColumn="chunk_id"
        )

    for chunkId in stale:
        delete_table_row(session, supabaseUrl, CHUNKS_TABLE, "chunk_id", chunkId)

    return {"stored": len(toStore), "removed": len(stale)}


def load_document_statuses(session: requests.Session, supabaseUrl: str) -> dict[str, str]:
    """Return the status of every document in the table documents, keyed by id."""
    rows = load_all_rows(session, supabaseUrl, DOCUMENTS_TABLE, columns="id,status")
    return {row["id"]: row.get("status") for row in rows}


def load_stored_chunks(session: requests.Session, supabaseUrl: str) -> dict[str, dict[str, str]]:
    """Return document_id and text_hash of every stored chunk, keyed by chunk_id."""
    rows = load_all_rows(session, supabaseUrl, CHUNKS_TABLE, columns="chunk_id,document_id,text_hash")
    return {row["chunk_id"]: row for row in rows}


def group_by_document(chunks: Iterable[Chunk]) -> dict[str, list[Chunk]]:
    """Group the chunks by their document_id, keeping their order."""
    grouped: dict[str, list[Chunk]] = {}
    for chunk in chunks:
        grouped.setdefault(chunk.document_id, []).append(chunk)
    return grouped


def select_chunks_to_store(chunks: list[Chunk], stored: dict[str, dict[str, str]]) -> list[Chunk]:
    """Keep only new chunks and those whose embedding text changed."""
    return [
        chunk for chunk in chunks
        if stored.get(chunk.chunk_id, {}).get("text_hash") != chunk.text_hash
    ]


def find_stale_chunk_ids(
    documentId: str, chunks: list[Chunk], stored: dict[str, dict[str, str]]
) -> list[str]:
    """Return the stored chunk_ids of a document that its new chunks no longer contain."""
    newIds = {chunk.chunk_id for chunk in chunks}
    return sorted(
        chunkId for chunkId, row in stored.items()
        if row.get("document_id") == documentId and chunkId not in newIds
    )


def build_row(chunk: Chunk, embedding: list[float]) -> dict[str, Any]:
    """Add the embedding vector to the stored chunk fields."""
    return {**chunk.model_dump(), "embedding_vector": embedding}


# Local command: index chunks from disk in the live Supabase table.


def read_chunks(chunksFolder: Path = CHUNKS_FOLDER) -> list[Chunk]:
    """Read all local *Chunks.jsonl files in filename order."""
    if not chunksFolder.is_dir():
        raise FileNotFoundError(
            f"{chunksFolder} does not exist. Run the parser and the chunking first."
        )

    chunks: list[Chunk] = []
    for path in sorted(chunksFolder.glob("*Chunks.jsonl")):
        with path.open(encoding="utf-8") as file:
            for line in file:
                if line.strip():
                    chunks.append(Chunk.model_validate_json(line))
    return chunks


def main() -> int:
    settings = load_database_api_settings()
    supabaseUrl = settings.supabaseUrl
    supabaseKey = settings.supabaseApiKey
    if not supabaseUrl or not supabaseKey:
        print("SUPABASE_URL or SUPABASE_API_KEY is missing. Add both to setup/.env.")
        return 1

    chunks = read_chunks()
    print(f"Read {len(chunks)} chunks from {CHUNKS_FOLDER.relative_to(REPOSITORY_ROOT)}")

    session = create_database_session(supabaseKey)
    report = update_all_chunks(session, supabaseUrl, create_openai_client(), chunks)
    print(json.dumps(report, indent=2))
    return 1 if report["documents_failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
