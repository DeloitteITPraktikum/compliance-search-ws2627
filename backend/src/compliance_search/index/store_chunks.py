"""Store the chunks with their embeddings in the Supabase table ``chunks`` (DEL-102).

Run the parser and the chunking first, so that data/chunks/ exists:

    uv run --project backend python backend/src/compliance_search/processing/parsing/main.py
    uv run --project backend python backend/src/compliance_search/processing/chunking/main.py

Then:

    uv run --env-file setup/.env --project backend python backend/src/compliance_search/index/store_chunks.py

Needs GATEWAY_KEY (embeddings), SUPABASE_URL and SUPABASE_API_KEY (database)
in setup/.env.

Each chunk becomes one row of the table ``chunks``. The table has one column
per chunk field (chunk_id, document_id, text, label, page_start, text_hash, ...,
see processing/chunks.py) plus ``embedding_vector`` for the 1024 values of the
embedding of embedding_text. document_id must already exist in ``documents``.

Chunks whose text_hash is already stored are skipped, so they are never
embedded twice (budget). Rows are upserted on ``chunk_id``, so a second run creates
no duplicates.

Rows are sent in batches with one request each. insertTableRow from
database_api.py writes one row per request, which would take about 18 minutes
for 1,000 chunks because of the limit of 60 requests per minute.
"""
import os
import sys
from pathlib import Path
from typing import Any

import requests

from compliance_search.clients.database_api import searchTableRows
from compliance_search.clients.embedding_api import createEmbeddings, startEmbeddingClient
from compliance_search.clients.general_REST_api import sendApiRequest, startSession
from compliance_search.processing.chunks import Chunk

REPOSITORY_ROOT = Path(__file__).resolve().parents[4]
CHUNKS_FOLDER = REPOSITORY_ROOT / "data" / "chunks"

CHUNKS_TABLE = "chunks"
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


def loadStoredHashes(session: requests.Session, supabaseUrl: str) -> dict[str, str]:
    """Return the text_hash of every chunk already stored, keyed by chunk id.

    Args:
        session: Authenticated Supabase session.
        supabaseUrl: Supabase project URL.

    Returns:
        A mapping from chunk id to its stored text_hash.
    """
    storedHashes: dict[str, str] = {}
    offset = 0
    while True:
        rows = searchTableRows(
            session,
            supabaseUrl,
            CHUNKS_TABLE,
            {},
            columns="chunk_id,text_hash",
            limit=PAGE_SIZE,
            offset=offset,
        )
        for row in rows:
            storedHashes[row["chunk_id"]] = row.get("text_hash")
        if len(rows) < PAGE_SIZE:
            return storedHashes
        offset += PAGE_SIZE


def selectChunksToStore(chunks: list[Chunk], storedHashes: dict[str, str]) -> list[Chunk]:
    """Keep only chunks that are new or whose text changed.

    Args:
        chunks: All chunks read from data/chunks/.
        storedHashes: text_hash per chunk id already in the database.

    Returns:
        The chunks that need an embedding and a database row.
    """
    return [chunk for chunk in chunks if storedHashes.get(chunk.chunk_id) != chunk.text_hash]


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


def storeChunks(
    session: requests.Session,
    supabaseUrl: str,
    embeddingClient: Any,
    chunks: list[Chunk],
    batchSize: int = BATCH_SIZE,
) -> dict[str, int]:
    """Embed the chunks and upsert them into the table chunks, batch by batch.

    A failing batch is reported and skipped, the other batches still run.

    Args:
        session: Authenticated Supabase session.
        supabaseUrl: Supabase project URL.
        embeddingClient: OpenAI-compatible gateway client.
        chunks: The chunks to store.
        batchSize: Number of chunks per embedding call and database insert.

    Returns:
        Counts of stored and failed chunks.
    """
    stored = 0
    failed = 0
    for start in range(0, len(chunks), batchSize):
        batch = chunks[start:start + batchSize]
        try:
            embeddings = createEmbeddings(embeddingClient, [chunk.embedding_text for chunk in batch])
            rows = [buildRow(chunk, embedding) for chunk, embedding in zip(batch, embeddings)]
            saveRows(session, supabaseUrl, rows)
            stored += len(batch)
        except Exception as error:
            failed += len(batch)
            documentIds = sorted({chunk.document_id for chunk in batch})
            print(f"ERROR: could not store {len(batch)} chunks of {', '.join(documentIds)}: {error}")
            if isinstance(error, requests.HTTPError) and "foreign key" in getattr(error.response, "text", ""):
                print("       A document is missing in the table documents (see DEL-98).")
    return {"stored": stored, "failed": failed}


def main() -> int:
    supabaseUrl = os.environ.get("SUPABASE_URL")
    supabaseKey = os.environ.get("SUPABASE_API_KEY")
    if not supabaseUrl or not supabaseKey:
        print("SUPABASE_URL or SUPABASE_API_KEY is missing. Add both to setup/.env.")
        return 1

    chunks = readChunks()
    print(f"Read {len(chunks)} chunks from {CHUNKS_FOLDER.relative_to(REPOSITORY_ROOT)}")

    session = startSession(supabaseKey, headers={"apikey": supabaseKey})
    storedHashes = loadStoredHashes(session, supabaseUrl)
    toStore = selectChunksToStore(chunks, storedHashes)
    print(f"{len(chunks) - len(toStore)} unchanged, {len(toStore)} new or changed")

    if not toStore:
        print("Nothing to do.")
        return 0

    result = storeChunks(session, supabaseUrl, startEmbeddingClient(), toStore)
    print(f"Stored {result['stored']} chunks, {result['failed']} failed")
    return 1 if result["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
