"""Bring the table ``chunks`` in line with the table ``documents`` (DEL-102).

Called at the end of the nightly document sync (sync/document_sync_db.py), after
the documents and PDFs are up to date in Supabase:

1. download_documents: active PDFs and metadata from Supabase into data/
2. parsing:            data/pdfs/active/ -> data/pdfs/parsed/
3. chunking:           data/pdfs/parsed/ -> data/chunks/
4. store_chunks:       data/chunks/ -> table chunks (new, changed, removed)

Can also be run on its own:

    uv run --env-file setup/.env --project backend python backend/src/compliance_search/index/update_chunks.py
"""
import json
import sys
from typing import Any

from compliance_search.clients.rest.general_rest_api import startSession
from compliance_search.clients.openai.general_openai_api import createOpenAIClient
from compliance_search.clients.clients_config import loadDatabaseApiSettings
from compliance_search.index.download_documents import downloadDocuments
from compliance_search.index.store_chunks import readChunks, updateAllChunks
from compliance_search.processing.chunking import main as chunking
from compliance_search.processing.parsing import main as parsing


def updateChunks(supabaseUrl: str, supabaseApiKey: str, gatewayKey: str | None = None) -> dict[str, Any]:
    """Run download, parsing, chunking and the chunk update one after the other.

    Args:
        supabaseUrl: Supabase project URL.
        supabaseApiKey: Supabase secret key.
        gatewayKey: Key for the embedding gateway. If omitted, GATEWAY_KEY is used.

    Returns:
        The reports of the download and of the chunk update.

    Raises:
        RuntimeError: If a document could not be downloaded or updated, so the
            workflow fails and the team is notified. Everything that worked is
            already saved.
    """
    session = startSession(supabaseApiKey, headers={"apikey": supabaseApiKey})

    downloadReport = downloadDocuments(session, supabaseUrl)
    parsing.main()
    chunking.main()
    chunkReport = updateAllChunks(
        session,
        supabaseUrl,
        createOpenAIClient(apiKey=gatewayKey),
        readChunks(),
    )

    report = {"download": downloadReport, "chunks": chunkReport}
    print(json.dumps(report, indent=2))
    if downloadReport["failed"] or chunkReport["documents_failed"]:
        raise RuntimeError("Chunk update failed for some documents, see the errors above.")
    return report


def main() -> int:
    settings = loadDatabaseApiSettings()
    supabaseUrl = settings.supabaseUrl
    supabaseKey = settings.supabaseApiKey
    if not supabaseUrl or not supabaseKey:
        print("SUPABASE_URL or SUPABASE_API_KEY is missing. Add both to setup/.env.")
        return 1
    updateChunks(supabaseUrl, supabaseKey)
    return 0


if __name__ == "__main__":
    sys.exit(main())
