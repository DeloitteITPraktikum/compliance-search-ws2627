from typing import Any

import requests

from compliance_search.clients.rest.general_rest_api import sendApiRequest


def listDocuments(
    session: requests.Session,
    docsUrl: str,
    changedSince: str | None = None,
) -> dict[str, Any]:
    """Retrieve document records from the document API.

    When ``changedSince`` is provided, it is sent as the ``changed_since`` query
    parameter; otherwise the endpoint is asked for its full document listing.
    The request uses a 60-second timeout.

    Args:
        session: Configured HTTP session used for the request.
        docsUrl: Base URL of the document API, without a trailing slash.
        changedSince: Optional server timestamp used to request only newer
            changes. The value is passed through unchanged.

    Returns:
        The decoded JSON response, expected to be a dictionary containing the
        document listing and any synchronization timestamp.

    Raises:
        requests.RequestException: If the request fails or the API returns an
            unsuccessful HTTP status.
        ValueError: If the response body is not valid JSON.
    """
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
    """Download the binary file for one document.

    Sends a ``GET`` request to
    ``{docsUrl}/documents/{doc_id}/file`` with a 60-second timeout. The response
    body is returned as-is; this function does not validate the file format or
    write it to disk.

    Args:
        session: Configured HTTP session used for the request.
        docsUrl: Base URL of the document API, without a trailing slash.
        doc_id: Identifier interpolated into the document file endpoint path.

    Returns:
        Raw response bytes, typically the document PDF.

    Raises:
        requests.RequestException: If the request fails or the API returns an
            unsuccessful HTTP status.
    """
    response = sendApiRequest(
        session,
        "GET",
        f"{docsUrl}/documents/{doc_id}/file",
        timeout=60,
    )
    return response.content