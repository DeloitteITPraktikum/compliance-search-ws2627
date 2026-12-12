"""Rebuild searchable chunks in memory after the nightly document sync.

Running this module on its own skips the document sync and writes to the
live Supabase chunks table. See ingestion/README.md for the command.
"""

import json
import os
import sys

from compliance_search.clients.openai.general_openai_api import createOpenAIClient
from compliance_search.clients.rest.database_api import createDatabaseSession
from compliance_search.ingestion.chunking.main import chunkDocuments
from compliance_search.ingestion.downloading.download import fetchActiveDocuments
from compliance_search.ingestion.indexing.store_chunks import updateAllChunks
from compliance_search.ingestion.parsing.main import parseDocuments


def updateChunks(
    supabaseUrl: str,
    supabaseApiKey: str,
    gatewayKey: str | None = None,
) -> dict[str, dict[str, int]]:
    """Pass active PDFs through the four stages and return the indexing report."""
    session = createDatabaseSession(supabaseApiKey)
    embeddingClient = createOpenAIClient(apiKey=gatewayKey)

    documents = fetchActiveDocuments(session, supabaseUrl)
    parsed = parseDocuments(documents)
    chunks = chunkDocuments(parsed)
    report = updateAllChunks(session, supabaseUrl, embeddingClient, chunks)

    if report["documents_failed"]:
        raise RuntimeError(
            "Chunk update failed for one or more documents. "
            "See the error messages above."
        )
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
        report = updateChunks(supabaseUrl, supabaseApiKey, gatewayKey)
    except Exception as error:
        print(f"In-memory chunk update failed: {error}")
        return 1

    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
