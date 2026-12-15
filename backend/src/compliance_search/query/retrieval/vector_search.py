"""Retrieve the nearest indexed passages in cosine similarity order."""
import json
import sys
from collections.abc import Sequence

import requests

from compliance_search.backend_config import (
    CHUNKS_TABLE,
    RETRIEVAL_MATCH_COUNT,
    RETRIEVAL_MATCH_FUNCTION,
    RETRIEVAL_MIN_SIMILARITY,
    RETRIEVAL_REQUEST_TIMEOUT_SECONDS,
)
from compliance_search.clients.clients_config import load_database_api_settings
from compliance_search.clients.openai.embedding_api import create_embedding
from compliance_search.clients.openai.general_openai_api import create_openai_client
from compliance_search.clients.rest.database_api import create_database_session, search_table_rows
from compliance_search.clients.rest.general_rest_api import send_api_request
from compliance_search.models import Chunk

MATCH_FUNCTION = RETRIEVAL_MATCH_FUNCTION
MATCH_COUNT = RETRIEVAL_MATCH_COUNT
# The RPC requires a threshold. -1 includes the full cosine similarity range.
MIN_SIMILARITY = RETRIEVAL_MIN_SIMILARITY
CHUNK_COLUMNS = ",".join(Chunk.model_fields)


def search_similar_chunks(
    session: requests.Session, supabaseUrl: str, embedding: Sequence[float],
) -> list[str]:
    """Return chunk IDs ranked by similarity, best first."""
    if not embedding:
        raise ValueError("embedding must not be empty.")
    response = send_api_request(
        session,
        "POST",
        f"{supabaseUrl.rstrip('/')}/rest/v1/rpc/{MATCH_FUNCTION}",
        jsonData={
            "query_embedding": list(embedding),
            "match_count": MATCH_COUNT,
            "min_similarity": MIN_SIMILARITY,
        },
        timeout=RETRIEVAL_REQUEST_TIMEOUT_SECONDS,
    )
    rows = response.json() if response.content else []
    return [row["chunk_id"] for row in rows]


def load_chunks_by_ids(
    session: requests.Session, supabase_url: str, chunk_ids: Sequence[str],
) -> list[Chunk]:
    """Restore the RPC order after the unordered PostgREST lookup."""
    if not chunk_ids:
        return []
    quoted = ",".join(json.dumps(key, ensure_ascii=False) for key in chunk_ids)
    rows = search_table_rows(
        session, supabase_url, CHUNKS_TABLE, {"chunk_id": f"in.({quoted})"},
        columns=CHUNK_COLUMNS, limit=len(chunk_ids),
    )
    by_id = {row["chunk_id"]: Chunk.model_validate(row) for row in rows}
    return [by_id[key] for key in chunk_ids if key in by_id]


def retrieve_passages(
    session: requests.Session, supabase_url: str, embedding: Sequence[float],
) -> list[Chunk]:
    ids = search_similar_chunks(session, supabase_url, embedding)
    return load_chunks_by_ids(session, supabase_url, ids)


def main() -> int:
    if len(sys.argv) < 2:
        print('Usage: vector_search.py "Your question"')
        return 1
    settings = load_database_api_settings()
    with create_openai_client() as client:
        embedding = create_embedding(client, " ".join(sys.argv[1:]))
    with create_database_session(settings.supabaseApiKey) as session:
        passages = retrieve_passages(session, settings.supabaseUrl, embedding)
    print(f"Found {len(passages)} chunks:")
    for chunk in passages:
        print(chunk.chunk_id)
    return 0


if __name__ == "__main__":
    sys.exit(main())
