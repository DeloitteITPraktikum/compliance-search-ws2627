"""Store and update the chunks with their embeddings in the Supabase table ``chunks`` (DEL-102).

Steps before (the nightly workflow runs them in this order):

    uv run --project backend python backend/src/compliance_search/index/download_documents.py
    uv run --project backend python backend/src/compliance_search/processing/parsing/main.py
    uv run --project backend python backend/src/compliance_search/processing/chunking/main.py

Then:

    uv run --env-file setup/.env --project backend python backend/src/compliance_search/index/store_chunks.py

Needs GATEWAY_KEY (embeddings), SUPABASE_URL and SUPABASE_API_KEY (database).

Each chunk becomes one row of the table ``chunks``: one column per chunk field
(chunk_id, document_id, text, label, page_start, text_hash, ..., see
processing/chunks.py) plus ``embedding_vector`` for the embedding of
embedding_text.

What happens per document:

- new or changed document: its new or changed chunks are embedded and upserted
  on ``chunk_id``; chunks that no longer exist in the new version are deleted.
- unchanged document: nothing happens, no embedding is created (budget).
- document that is no longer active (deleted, superseded, repealed): all its
  chunks are deleted. The row in ``documents`` stays (the sync keeps it).

Documents are processed one by one. If a document fails, its old chunks are
not deleted, the error is printed and the next document continues.

Rows are sent in batches of 100 per request. insertTableRow from
database_api.py writes one row per request, which would take about 18 minutes
for 1,000 chunks because of the limit of 60 requests per minute.
"""
import json
import os
import sys
from pathlib import Path
from typing import Any

import requests

from compliance_search.clients.database_api import deleteTableRow, searchTableRows
from compliance_search.clients.embedding_api import createEmbeddings, startEmbeddingClient
from compliance_search.clients.general_REST_api import sendApiRequest, startSession
from compliance_search.processing.chunks import Chunk

REPOSITORY_ROOT = Path(__file__).resolve().parents[4]
CHUNKS_FOLDER = REPOSITORY_ROOT / "data" / "chunks"

CHUNKS_TABLE = "chunks"
DOCUMENTS_TABLE = "documents"
ACTIVE = "active"
BATCH_SIZE = 100  # chunks per embedding call and per database insert
PAGE_SIZE = 1000  # Supabase returns at most 1000 rows per request

def readChunks(chunksFolder: Path = CHUNKS_FOLDER) -> list[Chunk]:
    """Read every chunk from the <document_id>Chunks.jsonl files.

    Args:
        chunksFolder: Folder written by the chunking (data/chunks/).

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
    """Return document_id and text_hash of every stored chunk, keyed by chunk_id."""
    rows = loadAllRows(session, supabaseUrl, CHUNKS_TABLE, "chunk_id,document_id,text_hash")
    return {row["chunk_id"]: row for row in rows}


def selectChunksToStore(chunks: list[Chunk], stored: dict[str, dict[str, str]]) -> list[Chunk]:
    """Keep only chunks that are new or whose text changed.

    Args:
        chunks: Chunks read from data/chunks/.
        stored: Stored chunks from loadStoredChunks.

    Returns:
        The chunks that need an embedding and a database row.
    """
    return [
        chunk for chunk in chunks
        if stored.get(chunk.chunk_id, {}).get("text_hash") != chunk.text_hash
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


def saveRows(session: requests.Session, supabaseUrl: str, rows: list[dict[str, Any]]) -> None:
    """Upsert many rows into the table chunks with one request.

    Uses the same Supabase upsert as insertTableRow (on_conflict=chunk_id), but for a
    whole batch instead of one row.

    Args:
        session: Authenticated Supabase session.
        supabaseUrl: Supabase project URL.
        rows: Rows built by buildRow.

    Raises:
        requests.HTTPError: If Supabase rejects the rows.
    """
    sendApiRequest(
        session,
        "POST",
        f"{supabaseUrl.rstrip('/')}/rest/v1/{CHUNKS_TABLE}",
        params={"on_conflict": "chunk_id"},
        jsonData=rows,
        headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
    )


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
        batchSize: Number of chunks per embedding call and database insert.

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
        saveRows(session, supabaseUrl, [buildRow(chunk, embedding) for chunk, embedding in zip(batch, embeddings)])

    for chunkId in stale:
        deleteTableRow(session, supabaseUrl, CHUNKS_TABLE, "chunk_id", chunkId)

    return {"stored": len(toStore), "removed": len(stale)}


def groupByDocument(chunks: list[Chunk]) -> dict[str, list[Chunk]]:
    """Group the chunks by their document_id, keeping their order."""
    grouped: dict[str, list[Chunk]] = {}
    for chunk in chunks:
        grouped.setdefault(chunk.document_id, []).append(chunk)
    return grouped


def updateAllChunks(
    session: requests.Session,
    supabaseUrl: str,
    embeddingClient: Any,
    chunks: list[Chunk],
) -> dict[str, int]:
    """Update the table chunks for all documents.

    1. Delete all chunks of documents that are no longer active.
    2. Update each active document that has chunks in data/chunks/.

    Args:
        session: Authenticated Supabase session.
        supabaseUrl: Supabase project URL.
        embeddingClient: OpenAI-compatible gateway client.
        chunks: All chunks read from data/chunks/.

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
    for documentId, documentChunks in groupByDocument(chunks).items():
        if statuses.get(documentId) != ACTIVE:
            print(f"{documentId}: skipped, not active in the table documents")
            continue
        try:
            result = updateDocument(session, supabaseUrl, embeddingClient, documentId, documentChunks, stored)
        except Exception as error:
            report["documents_failed"] += 1
            print(f"ERROR: could not update {documentId}, its old chunks are kept: {error}")
            continue
        if result["stored"] or result["removed"]:
            report["documents_updated"] += 1
            report["chunks_stored"] += result["stored"]
            report["chunks_removed"] += result["removed"]
            print(f"{documentId}: stored {result['stored']}, removed {result['removed']} chunks")
        else:
            report["documents_unchanged"] += 1

    return report


def main() -> int:
    supabaseUrl = os.environ.get("SUPABASE_URL")
    supabaseKey = os.environ.get("SUPABASE_API_KEY")
    if not supabaseUrl or not supabaseKey:
        print("SUPABASE_URL or SUPABASE_API_KEY is missing. Add both to setup/.env.")
        return 1

    chunks = readChunks()
    print(f"Read {len(chunks)} chunks from {CHUNKS_FOLDER.relative_to(REPOSITORY_ROOT)}")

    session = startSession(supabaseKey, headers={"apikey": supabaseKey})
    report = updateAllChunks(session, supabaseUrl, startEmbeddingClient(), chunks)
    print(json.dumps(report, indent=2))
    return 1 if report["documents_failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
