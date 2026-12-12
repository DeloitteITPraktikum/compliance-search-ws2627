"""Rebuild searchable chunks in memory after the nightly document sync.

Running this module on its own skips the document sync and writes to the
live Supabase chunks table. See ingestion/README.md for the command.
"""

import json
import os
import sys
from collections import Counter

from compliance_search.clients.openai.general_openai_api import create_openai_client
from compliance_search.clients.rest.database_api import create_database_session
from compliance_search.ingestion.chunking.chunk_documents import chunk_documents
from compliance_search.ingestion.downloading.download import fetch_active_documents
from compliance_search.ingestion.indexing.store_chunks import update_all_chunks
from compliance_search.ingestion.parsing.parse_documents import parse_documents


def update_chunks(
    supabaseUrl: str,
    supabaseApiKey: str,
    gatewayKey: str | None = None,
) -> dict[str, dict[str, int]]:
    """Index usable documents, then fail the refresh if any document failed."""
    session = create_database_session(supabaseApiKey)
    embeddingClient = create_openai_client(apiKey=gatewayKey)

    failures: Counter[str] = Counter()
    documents = fetch_active_documents(session, supabaseUrl, failures)
    parsed = parse_documents(documents, failures)
    chunks = chunk_documents(parsed, failures)
    report = update_all_chunks(session, supabaseUrl, embeddingClient, chunks)

    # Indexing consumes the upstream generators, so their counts are final only now.
    failures["index"] = report["documents_failed"]
    total = failures.total()
    if total:
        summary = ", ".join(f"{stage}={count}" for stage, count in failures.items() if count)
        noun = "document" if total == 1 else "documents"
        raise RuntimeError(f"Chunk update failed for {total} {noun} ({summary}).")
    return {"chunks": report}


def main() -> int:
    """Run the in-memory chunk update from environment variables."""

    supabaseUrl = os.environ.get("SUPABASE_URL")
    supabaseApiKey = os.environ.get("SUPABASE_API_KEY")
    gatewayKey = os.environ.get("GATEWAY_KEY")

    if not supabaseUrl:
        print("SUPABASE_URL is missing. Add it to setup/.env.")
        return 1

    if not supabaseApiKey:
        print("SUPABASE_API_KEY is missing. Add it to setup/.env.")
        return 1

    try:
        report = update_chunks(supabaseUrl, supabaseApiKey, gatewayKey)
    except Exception as error:
        print(f"In-memory chunk update failed: {error}")
        return 1

    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
