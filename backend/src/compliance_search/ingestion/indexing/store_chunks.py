"""Store and update the chunks with their embeddings in the Supabase table ``chunks`` (DEL-102).

The nightly sync (ingestion/sync/refresh_search_data.py) calls updateAllChunks through
ingestion/sync/update_chunks.py: the active PDFs are loaded from Supabase,
parsed and chunked in memory, and the chunks are passed in directly.

To run it by hand from local files instead, write out/chunks/ first:

    uv run --env-file setup/.env --project backend python backend/src/compliance_search/ingestion/downloading/download.py
    uv run --project backend python backend/src/compliance_search/ingestion/parsing/main.py
    uv run --project backend python backend/src/compliance_search/ingestion/chunking/main.py

Then:

    uv run --env-file setup/.env --project backend python backend/src/compliance_search/ingestion/indexing/store_chunks.py

Needs GATEWAY_KEY (embeddings), SUPABASE_URL and SUPABASE_API_KEY (database).

Each chunk becomes one row of the table ``chunks``: one column per chunk field
(chunk_id, document_id, text, label, page_start, text_hash, ..., see
compliance_search/models.py) plus ``embedding_vector`` for the embedding of
embedding_text.

What happens per document:

- new or changed document: its new or changed chunks are embedded and upserted
  on ``chunk_id``; chunks that no longer exist in the new version are deleted.
- unchanged document: nothing happens, no embedding is created (budget).
- document that is no longer active (deleted, superseded, repealed): all its
  chunks are deleted. The row in ``documents`` stays (the sync keeps it).

Documents are processed one by one. If a document fails, its old chunks are
not deleted, the error is printed and the next document continues.

Each row is upserted on ``chunk_id`` with insertTableRow from database_api.py.
Embeddings are created in batches of 100 chunks per gateway call.
"""
from collections.abc import Callable, Iterable
import json
import os
import sys
from pathlib import Path
from typing import Any

import requests

from compliance_search.clients.rest.database_api import deleteTableRow, insertTableRow, searchTableRows
from compliance_search.clients.openai.embedding_api import createEmbeddings
from compliance_search.clients.openai.general_openai_api import createOpenAIClient
from compliance_search.clients.rest.general_rest_api import startSession
from compliance_search.clients.clients_config import loadDatabaseApiSettings
from compliance_search.models import Chunk
from compliance_search.ingestion.local_output import CHUNKS_FOLDER, REPOSITORY_ROOT

CHUNKS_TABLE = os.environ.get("chunks_test", "chunks")
DOCUMENTS_TABLE = "documents"
ACTIVE = "active"
BATCH_SIZE = 100  # chunks per embedding call
PAGE_SIZE = 1000  # Supabase returns at most 1000 rows per request

def readChunks(chunksFolder: Path = CHUNKS_FOLDER) -> list[Chunk]:
    """Read every chunk from the <document_id>Chunks.jsonl files.

    Args:
        chunksFolder: Folder written by the chunking (out/chunks/).

    Returns:
        All chunks of all documents.

    Raises:
        FileNotFoundError: If the folder does not exist yet.
    """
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


def loadAllRows(
    session: requests.Session, supabaseUrl: str, table: str, columns: str
) -> list[dict[str, Any]]:
    """Read selected columns of every row of a table, page by page.

    Args:
        session: Authenticated Supabase session.
        supabaseUrl: Supabase project URL.
        table: Table name.
        columns: Comma-separated column names.

    Returns:
        All rows of the table.
    """
    rows: list[dict[str, Any]] = []
    offset = 0
    while True:
        page = searchTableRows(
            session, supabaseUrl, table, {}, columns=columns, limit=PAGE_SIZE, offset=offset
        )
        rows.extend(page)
        if len(page) < PAGE_SIZE:
            return rows
        offset += PAGE_SIZE


def loadDocumentStatuses(session: requests.Session, supabaseUrl: str) -> dict[str, str]:
    """Return the status of every document in the table documents, keyed by id."""
    rows = loadAllRows(session, supabaseUrl, DOCUMENTS_TABLE, "id,status")
    return {row["id"]: row.get("status") for row in rows}


def loadStoredChunks(session: requests.Session, supabaseUrl: str) -> dict[str, dict[str, str]]:
    """Return document_id, text_hash and chunker_version of every stored chunk, keyed by chunk_id."""
    rows = loadAllRows(session, supabaseUrl, CHUNKS_TABLE, "chunk_id,document_id,text_hash,chunker_version")
    return {row["chunk_id"]: row for row in rows}


def selectChunksToStore(chunks: list[Chunk], stored: dict[str, dict[str, str]]) -> list[Chunk]:
    """Keep new chunks and chunks whose text or version changed.

    Args:
        chunks: Chunks read from out/chunks/.
        stored: Stored chunks from loadStoredChunks.

    Returns:
        The chunks that need an embedding and a database row.
    """
    return [
        chunk for chunk in chunks
        if (
            stored.get(chunk.chunk_id, {}).get("text_hash") != chunk.text_hash
            or stored.get(chunk.chunk_id, {}).get("chunker_version")
            != chunk.chunker_version
        )
    ]


def findStaleChunkIds(
    documentId: str, chunks: list[Chunk], stored: dict[str, dict[str, str]]
) -> list[str]:
    """Return the stored chunk_ids of a document that its new chunks no longer contain."""
    newIds = {chunk.chunk_id for chunk in chunks}
    return sorted(
        chunkId for chunkId, row in stored.items()
        if row.get("document_id") == documentId and chunkId not in newIds
    )


def buildRow(chunk: Chunk, embedding: list[float]) -> dict[str, Any]:
    """Turn one chunk and its embedding into a row of the table chunks.

    Args:
        chunk: The chunk.
        embedding: The embedding of chunk.embedding_text.

    Returns:
        Every chunk field under its own column name, plus embedding_vector.
    """
    return {**chunk.model_dump(), "embedding_vector": embedding}


def updateDocument(
    session: requests.Session,
    supabaseUrl: str,
    embeddingClient: Any,
    documentId: str,
    chunks: list[Chunk],
    stored: dict[str, dict[str, str]],
    batchSize: int = BATCH_SIZE,
) -> dict[str, int]:
    """Bring the stored chunks of one document in line with its new chunks.

    New and changed chunks are embedded and upserted first. Only if that worked,
    chunks that no longer exist are deleted, so a failure never removes the old
    version of a document.

    Args:
        session: Authenticated Supabase session.
        supabaseUrl: Supabase project URL.
        embeddingClient: OpenAI-compatible gateway client.
        documentId: The document.
        chunks: All new chunks of this document.
        stored: Stored chunks from loadStoredChunks.
        batchSize: Number of chunks per embedding call.

    Returns:
        Counts of stored and removed chunks.

    Raises:
        Exception: Any error of the gateway or Supabase; the caller reports it.
    """
    toStore = selectChunksToStore(chunks, stored)
    stale = findStaleChunkIds(documentId, chunks, stored)

    for start in range(0, len(toStore), batchSize):
        batch = toStore[start:start + batchSize]
        embeddings = createEmbeddings(embeddingClient, [chunk.embedding_text for chunk in batch])
        if len(embeddings) != len(batch):
            raise RuntimeError("Embedding count does not match chunk count")
        for chunk, embedding in zip(batch, embeddings):
            insertTableRow(
                session, supabaseUrl, CHUNKS_TABLE, buildRow(chunk, embedding), conflictColumn="chunk_id"
            )

    for chunkId in stale:
        deleteTableRow(session, supabaseUrl, CHUNKS_TABLE, "chunk_id", chunkId)

    return {"stored": len(toStore), "removed": len(stale)}


def groupByDocument(chunks: Iterable[Chunk]) -> dict[str, list[Chunk]]:
    """Group the chunks by their document_id, keeping their order."""
    grouped: dict[str, list[Chunk]] = {}
    for chunk in chunks:
        grouped.setdefault(chunk.document_id, []).append(chunk)
    return grouped


def updateAllChunks(
    session: requests.Session,
    supabaseUrl: str,
    embeddingClient: Any,
    chunks: Iterable[Chunk],
    *,
    successfulDocumentIds: set[str] | None = None,
    documentBatches: Iterable[tuple[str, list[Chunk]]] | None = None,
    onDocumentStored: Callable[[str], None] | None = None,
) -> dict[str, int]:
    """Update the table chunks for all documents.

    1. Delete all chunks of documents that are no longer active.
    2. Update each active document that has chunks in the given chunks.

    Args:
        session: Authenticated Supabase session.
        supabaseUrl: Supabase project URL.
        embeddingClient: OpenAI-compatible gateway client.
        chunks: All chunks from readChunks (by hand), or an empty iterable
            when documentBatches is provided.
        successfulDocumentIds: Optional set of successfully stored document ids.
        documentBatches: Optional lazy stream of complete per-document chunks.
        onDocumentStored: Callback invoked immediately after successful storage.

    Returns:
        Counts of updated, unchanged, removed and failed documents and of
        stored and removed chunks.
    """
    statuses = loadDocumentStatuses(session, supabaseUrl)
    stored = loadStoredChunks(session, supabaseUrl)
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
            deleteTableRow(session, supabaseUrl, CHUNKS_TABLE, "document_id", documentId)
            removedChunks = sum(1 for row in stored.values() if row["document_id"] == documentId)
            report["documents_removed"] += 1
            report["chunks_removed"] += removedChunks
            print(f"{documentId}: no longer active ({statuses.get(documentId)}), removed {removedChunks} chunks")
        except Exception as error:
            report["documents_failed"] += 1
            print(f"ERROR: could not remove the chunks of {documentId}: {error}")

    # 2. Active documents are updated one by one.
    batches = documentBatches if documentBatches is not None else groupByDocument(chunks).items()
    for documentId, documentChunks in batches:
        if statuses.get(documentId) != ACTIVE:
            print(f"{documentId}: skipped, not active in the table documents")
            continue
        try:
            result = updateDocument(session, supabaseUrl, embeddingClient, documentId, documentChunks, stored)
        except Exception as error:
            report["documents_failed"] += 1
            print(f"ERROR: could not update {documentId}, its old chunks are kept: {error}")
            continue
        if successfulDocumentIds is not None:
            successfulDocumentIds.add(documentId)
        if result["stored"] or result["removed"]:
            report["documents_updated"] += 1
            report["chunks_stored"] += result["stored"]
            report["chunks_removed"] += result["removed"]
            print(f"{documentId}: stored {result['stored']}, removed {result['removed']} chunks")
        else:
            report["documents_unchanged"] += 1
        if onDocumentStored is not None:
            onDocumentStored(documentId)

    return report


def main() -> int:
    settings = loadDatabaseApiSettings()
    supabaseUrl = settings.supabaseUrl
    supabaseKey = settings.supabaseApiKey
    if not supabaseUrl or not supabaseKey:
        print("SUPABASE_URL or SUPABASE_API_KEY is missing. Add both to setup/.env.")
        return 1

    chunks = readChunks()
    print(f"Read {len(chunks)} chunks from {CHUNKS_FOLDER.relative_to(REPOSITORY_ROOT)}")

    session = startSession(supabaseKey, headers={"apikey": supabaseKey})
    report = updateAllChunks(session, supabaseUrl, createOpenAIClient(), chunks)
    print(json.dumps(report, indent=2))
    return 1 if report["documents_failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
