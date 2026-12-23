from typing import Any

import requests

from compliance_search.backend_config import DOCUMENT_API_TIMEOUT_SECONDS
from compliance_search.clients.rest.general_rest_api import send_api_request


def list_documents(
    session: requests.Session,
    docsUrl: str,
    changedSince: str | None = None,
) -> dict[str, Any]:
    """Return the document listing and sync timestamp, optionally filtered by changed_since."""
    params = {"changed_since": changedSince} if changedSince is not None else None
    response = send_api_request(
        session,
        "GET",
        f"{docsUrl}/documents",
        params=params,
        timeout=DOCUMENT_API_TIMEOUT_SECONDS,
    )
    return response.json()


def get_document(session: requests.Session, docs_url: str, document_id: str) -> dict[str, Any]:
    """Fetch the publisher metadata for one version and language."""
    response = send_api_request(
        session,
        "GET",
        f"{docs_url}/documents/{document_id}",
        timeout=DOCUMENT_API_TIMEOUT_SECONDS,
    )
    return response.json()


def download_documents(
    session: requests.Session,
    docsUrl: str,
    doc_id: str,
) -> bytes:
    """Return the raw document bytes without validating the format or writing to disk."""
    response = send_api_request(
        session,
        "GET",
        f"{docsUrl}/documents/{doc_id}/file",
        timeout=DOCUMENT_API_TIMEOUT_SECONDS,
    )
    return response.content
