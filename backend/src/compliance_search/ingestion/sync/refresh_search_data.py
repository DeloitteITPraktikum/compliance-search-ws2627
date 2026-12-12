"""Refresh the search data: bring documents and chunks in Supabase up to date.

First the document metadata and PDFs are synchronized from the document API
(sync_documents.py), then the chunks are rebuilt from the synchronized
documents (update_chunks.py). Runs every night in .github/workflows/refresh_search_data.yml:

    uv run --env-file setup/.env --project backend python backend/src/compliance_search/ingestion/sync/refresh_search_data.py
"""

import argparse
import json

from compliance_search.clients.clients_config import (
    load_database_api_settings,
    load_document_api_settings,
)
from compliance_search.ingestion.sync.sync_documents import sync_documents
from compliance_search.ingestion.sync.update_chunks import update_chunks


def refresh_search_data(*, force: bool = False) -> None:
    """Synchronize the documents, then update their chunks, and print both reports."""
    documentSettings = load_document_api_settings()
    databaseSettings = load_database_api_settings()
    if not documentSettings.gatewayKey:
        raise RuntimeError("GATEWAY_KEY fehlt!")
    if not databaseSettings.supabaseApiKey:
        raise RuntimeError("SUPABASE_API_KEY fehlt!")

    syncReport = sync_documents(
        documentSettings.docsUrl,
        documentSettings.gatewayKey,
        databaseSettings.supabaseUrl,
        databaseSettings.supabaseApiKey,
    )
    print(json.dumps(syncReport, indent=2, ensure_ascii=False))

    # Bring the chunks in line with the synchronized documents (DEL-102),
    # without writing PDFs, parsed lines or chunks to local files.
    chunkReport = update_chunks(
        databaseSettings.supabaseUrl,
        databaseSettings.supabaseApiKey,
        documentSettings.gatewayKey,
        force=force,
    )
    print(json.dumps(chunkReport, indent=2, ensure_ascii=False))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Refresh search data.")
    parser.add_argument("--force", action="store_true",
                        help="Reprocess all active supported documents.")
    args = parser.parse_args(argv)
    refresh_search_data(force=args.force)


if __name__ == "__main__":
    main()
