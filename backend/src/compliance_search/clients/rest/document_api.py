from typing import Any

import requests

from compliance_search.clients.rest.general_rest_api import sendApiRequest


def listDocuments(
    session: requests.Session,
    docsUrl: str,
    changedSince: str | None = None,
) -> dict[str, Any]:
    """Return the document listing and sync timestamp, optionally filtered by changed_since."""
    params = {"changed_since": changedSince} if changedSince is not None else None
    response = sendApiRequest(
        session,
        "GET",
        f"{docsUrl}/documents",
        params=params,
        timeout=60,
    )
    return response.json()


def downloadDocuments(
    session: requests.Session,
    docsUrl: str,
    doc_id: str,
) -> bytes:
    """Return the raw document bytes without validating the format or writing to disk."""
    response = sendApiRequest(
        session,
        "GET",
        f"{docsUrl}/documents/{doc_id}/file",
        timeout=60,
    )
    return response.content
