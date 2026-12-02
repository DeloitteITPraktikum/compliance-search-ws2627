import json
from pathlib import Path
from typing import Any

import requests

from compliance_search.clients.rest.general_rest_api import sendApiRequest


def healthCheck(session: requests.Session, docsUrl: str) -> bool:
    """Check whether the document API responds to its health endpoint.

    Sends a ``GET`` request to ``{docsUrl}/health`` with a 10-second timeout.
    Any request-level failure is treated as an unhealthy API; this function
    does not raise those failures to the caller.

    Args:
        session: Configured HTTP session used for the request.
        docsUrl: Base URL of the document API, without a trailing slash.

    Returns:
        ``True`` if the endpoint returns a successful HTTP response, otherwise
        ``False`` for a ``requests.RequestException``.
    """
    try:
        sendApiRequest(session, "GET", f"{docsUrl}/health", timeout=10)
        return True
    except requests.RequestException:
        return False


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


def getChangedDocuments(
    session: requests.Session,
    docsUrl: str,
    stateFile: Path,
    changedSince: str | None = None,
) -> dict[str, Any]:
    """Retrieve document changes since an explicit or saved server timestamp.

    An explicit ``changedSince`` takes precedence. If it is omitted and
    ``stateFile`` exists, the function reads the ``server_time`` value from
    that UTF-8 JSON file and passes it to :func:`listDocuments`. This function
    does not update the state file.

    Args:
        session: Configured HTTP session used for the API request.
        docsUrl: Base URL of the document API, without a trailing slash.
        stateFile: JSON state file that may contain a ``server_time`` value.
        changedSince: Optional timestamp override. When omitted, saved state is
            used if available; otherwise all documents are requested.

    Returns:
        The decoded document API response.

    Raises:
        OSError: If an existing state file cannot be read.
        json.JSONDecodeError: If an existing state file is not valid JSON.
        requests.RequestException: If the document API request fails.
        ValueError: If the API response is not valid JSON.
    """
    if changedSince is None and stateFile.exists():
        with stateFile.open("r", encoding="utf-8") as file:
            state = json.load(file)
        changedSince = state.get("server_time")

    result = listDocuments(session, docsUrl, changedSince)
    return result


def downloadMetadata(
    session: requests.Session,
    docsUrl: str,
    doc_id: str,
) -> dict[str, Any]:
    """Fetch one document's metadata by its identifier.

    Sends a ``GET`` request to ``{docsUrl}/documents/{doc_id}`` with a
    60-second timeout and decodes the JSON response.

    Args:
        session: Configured HTTP session used for the request.
        docsUrl: Base URL of the document API, without a trailing slash.
        doc_id: Identifier interpolated into the document endpoint path.

    Returns:
        The decoded metadata response as a dictionary.

    Raises:
        requests.RequestException: If the request fails or the API returns an
            unsuccessful HTTP status.
        ValueError: If the response body is not valid JSON.
    """
    response = sendApiRequest(
        session,
        "GET",
        f"{docsUrl}/documents/{doc_id}",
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