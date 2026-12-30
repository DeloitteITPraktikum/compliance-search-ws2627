"""Update searchable chunks and embeddings in Supabase.

The nightly sync supplies chunks in memory. The local command reads
out/chunks/ and writes to the same live table. See ingestion/README.md.
"""
import json
import sys
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import requests

from compliance_search.backend_config import (
    ACTIVE_DOCUMENT_STATUS,
    CHUNKS_TABLE,
    DELETED_DOCUMENT_STATUS,
    DOCUMENTS_TABLE,
)
from compliance_search.clients.clients_config import load_database_api_settings
from compliance_search.clients.openai.embedding_api import create_embeddings
from compliance_search.clients.openai.general_openai_api import create_openai_client
from compliance_search.clients.rest.database_api import (
    create_database_session,
    delete_table_rows,
    load_all_rows,
    insert_table_rows,
    update_table_fields,
)
from compliance_search.ingestion.local_output import CHUNKS_FOLDER, REPOSITORY_ROOT
from compliance_search.models import Chunk

ACTIVE = ACTIVE_DOCUMENT_STATUS
StoredChunks = dict[str, dict[str, Any]]
METADATA_FIELDS = tuple(
    name for name in Chunk.model_fields
    if name not in {"chunk_id", "text", "embedding_text", "text_hash", "chunker_version"}
)


def read_chunks(chunksFolder: Path = CHUNKS_FOLDER) -> list[Chunk]:
    """Read every chunk from the <document_id>Chunks.jsonl files."""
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


def load_document_statuses(session: requests.Session, supabaseUrl: str) -> dict[str, str]:
    """Return the status of every document in the table documents, keyed by id."""
    rows = load_all_rows(
        session, supabaseUrl, DOCUMENTS_TABLE, filters={"order": "id.asc"}, columns="id,status"
    )
    return {row["id"]: row.get("status") for row in rows}


def load_stored_chunks(session: requests.Session, supabaseUrl: str) -> StoredChunks:
    """Load stored chunk hashes and metadata once, without texts or vectors."""
    columns = ",".join(("chunk_id", "text_hash", "chunker_version", *METADATA_FIELDS))
    rows = load_all_rows(
        session, supabaseUrl, CHUNKS_TABLE, filters={"order": "chunk_id.asc"}, columns=columns
    )
    return {row["chunk_id"]: row for row in rows}


def select_chunk_updates(
    chunks: list[Chunk], stored: StoredChunks,
) -> tuple[list[Chunk], dict[str, dict[str, Any]]]:
    """Separate chunks needing embeddings from metadata-only patches."""
    to_embed = []
    patches = {}
    for chunk in chunks:
        row = stored.get(chunk.chunk_id)
        if (
            row is None
            or row.get("text_hash") != chunk.text_hash
            or row.get("chunker_version") != chunk.chunker_version
        ):
            to_embed.append(chunk)
            continue
        changes = {
            field: getattr(chunk, field) for field in METADATA_FIELDS
            if row.get(field) != getattr(chunk, field)
        }
        if changes:
            patches[chunk.chunk_id] = changes
    return to_embed, patches


def find_stale_chunk_ids(documentId: str, chunks: list[Chunk], stored: StoredChunks) -> list[str]:
    """Return stored chunks for a document that are absent from its new version."""
    new_ids = {chunk.chunk_id for chunk in chunks}
    return sorted(
        chunk_id for chunk_id, row in stored.items()
        if row.get("document_id") == documentId and chunk_id not in new_ids
    )


def build_row(chunk: Chunk, embedding: list[float]) -> dict[str, Any]:
    """Turn one chunk and its embedding into a row of the table chunks."""
    return {**chunk.model_dump(), "embedding_vector": embedding}


def update_document(
    session: requests.Session,
    supabaseUrl: str,
    embeddingClient: Any,
    documentId: str,
    chunks: list[Chunk],
    stored: StoredChunks,
) -> dict[str, int]:
    """Bring one document's stored chunks in line with its new chunks.

    Compute every embedding before writing rows. Remove stale rows only after
    all changed chunks and metadata have been stored successfully.
    """
    to_embed, patches = select_chunk_updates(chunks, stored)
    stale = find_stale_chunk_ids(documentId, chunks, stored)

    embeddings = create_embeddings(embeddingClient, [chunk.embedding_text for chunk in to_embed])
    if len(embeddings) != len(to_embed):
        raise RuntimeError("Embedding count does not match chunk count")
    if to_embed:
        rows = [
            build_row(chunk, embedding)
            for chunk, embedding in zip(to_embed, embeddings, strict=True)
        ]
        insert_table_rows(
            session,
            supabaseUrl,
            CHUNKS_TABLE,
            rows,
            conflict_column="chunk_id",
        )

    for chunk_id, fields in patches.items():
        rows = update_table_fields(
            session,
            supabaseUrl,
            CHUNKS_TABLE,
            "chunk_id",
            chunk_id,
            fields,
            columns="chunk_id",
        )
        if len(rows) != 1:
            raise RuntimeError(f"Could not update metadata for {chunk_id}")

    if stale:
        delete_table_rows(session, supabaseUrl, CHUNKS_TABLE, "chunk_id", stale)

    return {"stored": len(to_embed) + len(patches), "removed": len(stale)}


def group_by_document(chunks: Iterable[Chunk]) -> dict[str, list[Chunk]]:
    """Group chunks by document_id while preserving their order."""
    grouped: dict[str, list[Chunk]] = {}
    for chunk in chunks:
        grouped.setdefault(chunk.document_id, []).append(chunk)
    return grouped


def remove_deleted_chunks(
    session: requests.Session,
    supabase_url: str,
    statuses: dict[str, str],
    stored_counts: Counter[str],
) -> dict[str, int]:
    """Delete chunks of documents marked deleted, including on an otherwise idle run.

    Superseded and repealed documents keep their chunks. The database function
    match_chunks hides them from search because it only returns active documents.
    """
    report = {
        "documents_updated": 0,
        "documents_unchanged": 0,
        "documents_removed": 0,
        "documents_failed": 0,
        "chunks_stored": 0,
        "chunks_removed": 0,
    }
    deleted_documents = [
        document_id
        for document_id in sorted(stored_counts)
        if statuses.get(document_id) == DELETED_DOCUMENT_STATUS
    ]
    for document_id in deleted_documents:
        try:
            delete_table_rows(
                session,
                supabase_url,
                CHUNKS_TABLE,
                "document_id",
                [document_id],
            )
            report["documents_removed"] += 1
            report["chunks_removed"] += stored_counts[document_id]
            print(f"{document_id}: deleted, removed {stored_counts[document_id]} chunks")
        except Exception as error:
            report["documents_failed"] += 1
            print(f"ERROR: could not remove chunks for deleted document {document_id}: {error}")
    return report


def _record_chunk_update(report: dict[str, int], document_id: str, result: dict[str, int]) -> None:
    """Count the changes from one successful update_document call."""
    if result["stored"] or result["removed"]:
        report["documents_updated"] += 1
        report["chunks_stored"] += result["stored"]
        report["chunks_removed"] += result["removed"]
        print(f"{document_id}: stored {result['stored']}, removed {result['removed']} chunks")
    else:
        report["documents_unchanged"] += 1


def update_all_chunks(
    session: requests.Session,
    supabaseUrl: str,
    embeddingClient: Any,
    chunks: Iterable[Chunk],
) -> dict[str, int]:
    """Remove deleted documents' chunks and update active documents one by one."""
    statuses = load_document_statuses(session, supabaseUrl)
    stored = load_stored_chunks(session, supabaseUrl)
    stored_counts = Counter(row["document_id"] for row in stored.values())
    report = remove_deleted_chunks(session, supabaseUrl, statuses, stored_counts)

    for document_id, document_chunks in group_by_document(chunks).items():
        if statuses.get(document_id) != ACTIVE:
            print(f"{document_id}: skipped, not active in the table documents")
            continue
        try:
            result = update_document(
                session, supabaseUrl, embeddingClient, document_id, document_chunks, stored
            )
            _record_chunk_update(report, document_id, result)
        except Exception as error:
            report["documents_failed"] += 1
            print(f"ERROR: could not update {document_id}: {error}")
    return report


def main() -> int:
    settings = load_database_api_settings()
    supabase_url = settings.supabaseUrl
    supabase_key = settings.supabaseApiKey
    if not supabase_url or not supabase_key:
        print("SUPABASE_API_KEY is missing. Add it to setup/.env.")
        return 1

    chunks = read_chunks()
    print(f"Read {len(chunks)} chunks from {CHUNKS_FOLDER.relative_to(REPOSITORY_ROOT)}")

    session = create_database_session(supabase_key)
    report = update_all_chunks(session, supabaseUrl=supabase_url, embeddingClient=create_openai_client(), chunks=chunks)
    print(json.dumps(report, indent=2))
    return 1 if report["documents_failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
