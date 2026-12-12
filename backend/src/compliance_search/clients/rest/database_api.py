"""Supabase REST and Storage API client."""

import hashlib
import json
import math
import uuid
from collections.abc import Mapping, Sequence
from typing import Any

import requests
from compliance_search.clients.rest.general_rest_api import sendApiRequest

# Standard table functions
def insertTableRow(
    session: requests.Session,
    supabaseUrl: str,
    table: str,
    row: Mapping[str, Any],
    *,
    conflictColumn: str | None = None,
    timeout: int = 30,
) -> list[dict[str, Any]]:
    """Insert one row into Supabase, optionally merging on a conflict column.

    The operation requests the inserted row representation. When
    ``conflictColumn`` is set, PostgREST is asked to merge a row with the same
    unique-column value rather than returning a conflict.

    Args:
        session: Authenticated HTTP session.
        supabaseUrl: Base URL of the Supabase project.
        table: Name of the target table. Must not be empty or contain
            ``/``, ``?``, or ``#``.
        row: Column names and values for the row. Must contain at least one
            entry.
        conflictColumn: Optional unique column used to find a row to merge. It
            must be present in ``row``.
        timeout: Request timeout in seconds.

    Returns:
        Inserted or upserted row representations, or an empty list if the
        response has no body.

    Raises:
        ValueError: If the table, row, or conflict column is invalid.
        requests.RequestException: If the request fails or Supabase returns an
            unsuccessful HTTP status.
        ValueError: If a non-empty response body is not valid JSON.
    """
    if not table or any(character in table for character in "/?#"):
        raise ValueError("table is invalid.")
    if not row:
        raise ValueError("row must not be empty.")
    if conflictColumn is not None and (
        not conflictColumn
        or any(character in conflictColumn for character in "/?#,")
        or conflictColumn not in row
    ):
        raise ValueError("conflictColumn must be a column present in row.")

    headers = (
        {"Prefer": "resolution=merge-duplicates,return=representation"}
        if conflictColumn is not None
        else {"Prefer": "return=representation"}
    )
    params = {"on_conflict": conflictColumn} if conflictColumn is not None else None

    response = sendApiRequest(
        session,
        "POST",
        f"{supabaseUrl.rstrip('/')}/rest/v1/{table}",
        params=params,
        jsonData=dict(row),
        headers=headers,
        timeout=timeout,
    )
    return response.json() if response.content else []


# Search table rows using PostgREST filters.
def searchTableRows(
    session: requests.Session,
    supabaseUrl: str,
    table: str,
    filters: Mapping[str, str],
    *,
    columns: str = "*",
    limit: int | None = None,
    offset: int | None = None,
    timeout: int = 30,
) -> list[dict[str, Any]]:
    """Select rows from a Supabase table using PostgREST query parameters.

    Filters use Supabase/PostgREST syntax, for example:
    ``{"status": "eq.active", "doc_type": "eq.consolidated"}``.
    ``columns`` is sent as the ``select`` expression. ``limit`` and ``offset``
    provide optional pagination; no ordering clause is added.

    Args:
        session: Authenticated Supabase session.
        supabaseUrl: Base URL of the Supabase project.
        table: Name of the source table.
        filters: PostgREST filter parameters keyed by column name.
        columns: Comma-separated PostgREST selection expression.
        limit: Optional maximum number of returned rows.
        offset: Optional number of rows to skip.
        timeout: Request timeout in seconds.

    Returns:
        A list of matching table rows.

    Raises:
        ValueError: If the table, columns, limit, or offset is invalid.
        requests.RequestException: If the request fails or Supabase returns an
            unsuccessful HTTP status.
        ValueError: If the response body is not valid JSON.
    """
    if not table or any(character in table for character in "/?#"):
        raise ValueError("table is invalid.")
    if not columns.strip():
        raise ValueError("columns must not be empty.")
    if limit is not None and limit < 1:
        raise ValueError("limit must be at least 1.")
    if offset is not None and offset < 0:
        raise ValueError("offset must not be negative.")

    params: dict[str, str] = {
        "select": columns,
        **dict(filters),
    }
    if limit is not None:
        params["limit"] = str(limit)
    if offset is not None:
        params["offset"] = str(offset)

    response = sendApiRequest(
        session,
        "GET",
        f"{supabaseUrl.rstrip('/')}/rest/v1/{table}",
        params=params,
        timeout=timeout,
    )
    return response.json()


# Print every row in a table as formatted JSON.
def printTable(
    session: requests.Session,
    supabaseUrl: str,
    table: str,
    *,
    pageSize: int = 1000,
    timeout: int = 30,
) -> list[dict[str, Any]]:
    """Fetch all rows in pages, print them as JSON, and return them.

    Requests pages using increasing offsets until a page contains fewer than
    ``pageSize`` rows. No ordering is specified, so stable row order is not
    guaranteed by this helper.

    Args:
        session: Authenticated Supabase session.
        supabaseUrl: Base URL of the Supabase project.
        table: Name of the table to read.
        pageSize: Number of rows to request per page.
        timeout: Request timeout in seconds.

    Returns:
        All fetched row dictionaries in the order received.

    Side Effects:
        Writes the complete result as indented JSON to stdout.

    Raises:
        ValueError: If the table name or page size is invalid, or the response
            body is not valid JSON.
        requests.RequestException: If any page request fails.
    """
    if pageSize < 1:
        raise ValueError("pageSize must be at least 1.")

    rows: list[dict[str, Any]] = []
    offset = 0
    while True:
        page = searchTableRows(
            session,
            supabaseUrl,
            table,
            {},
            limit=pageSize,
            offset=offset,
            timeout=timeout,
        )
        rows.extend(page)
        if len(page) < pageSize:
            break
        offset += pageSize

    print(json.dumps(rows, indent=2, ensure_ascii=False))
    return rows


# Delete rows identified by one exact column value.
def deleteTableRow(
    session: requests.Session,
    supabaseUrl: str,
    table: str,
    column: str,
    value: str,
    *,
    timeout: int = 30,
) -> list[dict[str, Any]]:
    """Delete rows matching an exact PostgREST equality filter.

    The value is sent using PostgREST's ``eq`` filter, and Supabase is asked
    to return the deleted row representations.

    Args:
        session: Authenticated Supabase session.
        table: Name of the source table.
        column: Column used to identify the rows.
        supabaseUrl: Base URL of the Supabase project.
        value: Exact value expected in the column.
        timeout: Request timeout in seconds.

    Returns:
        Deleted row dictionaries, or an empty list if the response has no body.

    Raises:
        ValueError: If the table or column name is invalid, or the response
            body is not valid JSON.
        requests.RequestException: If the request fails or Supabase returns an
            unsuccessful HTTP status.
    """
    if not table or any(character in table for character in "/?#"):
        raise ValueError("table is invalid.")
    if not column or any(character in column for character in "/?#"):
        raise ValueError("column is invalid.")

    response = sendApiRequest(
        session,
        "DELETE",
        f"{supabaseUrl.rstrip('/')}/rest/v1/{table}",
        params={column: f"eq.{value}"},
        headers={"Prefer": "return=representation"},
        timeout=timeout,
    )
    return response.json() if response.content else []


# Read one field from the uniquely identified row in a table.
def getTableField(
    session: requests.Session,
    supabaseUrl: str,
    table: str,
    rowColumn: str,
    rowValue: str,
    column: str,
    *,
    timeout: int = 30,
) -> Any:
    """Return one field from the uniquely identified row in a Supabase table.

    Requests at most two rows so the helper can distinguish a unique match
    from a non-unique filter. The identifier filter uses PostgREST ``eq``.

    Args:
        session: Authenticated HTTP session.
        supabaseUrl: Base URL of the Supabase project.
        table: Name of the table to query.
        rowColumn: Column used to identify the row.
        rowValue: Value matched against ``rowColumn``.
        column: Field to select from the matching row.
        timeout: Request timeout in seconds.

    Returns:
        The selected field value, with a type determined by the returned JSON.

    Raises:
        LookupError: If no matching row exists.
        ValueError: If multiple rows match or an identifier is invalid.
        requests.RequestException: If the request fails or Supabase returns an
            unsuccessful HTTP status.
        ValueError: If the response body is not valid JSON.
    """
    for columnName in (rowColumn, column):
        if not columnName or any(character in columnName for character in "/?#,"):
            raise ValueError("column is invalid.")

    rows = searchTableRows(
        session,
        supabaseUrl,
        table,
        {rowColumn: f"eq.{rowValue}"},
        columns=column,
        limit=2,
        timeout=timeout,
    )
    if not rows:
        raise LookupError(f"No row found in {table} for {rowColumn}={rowValue!r}.")
    if len(rows) > 1:
        raise ValueError(f"Multiple rows found in {table} for {rowColumn}={rowValue!r}.")
    return rows[0][column]


# Update one field on the row selected by a column and value.
def updateTableField(
    session: requests.Session,
    supabaseUrl: str,
    table: str,
    rowColumn: str,
    rowValue: str,
    column: str,
    value: Any,
    *,
    timeout: int = 30,
) -> list[dict[str, Any]]:
    """Set one field on all rows matching the supplied equality filter.

    Sends a PostgREST ``PATCH`` request and asks Supabase to return the updated
    row representations. Every matching row is updated; uniqueness is the
    caller's responsibility.

    Args:
        session: Authenticated Supabase session.
        table: Name of the target table.
        supabaseUrl: Base URL of the Supabase project.
        rowColumn: Column used to identify the row.
        rowValue: Exact value expected in the identifying column.
        column: Column to update.
        value: New value for the column.
        timeout: Request timeout in seconds.

    Returns:
        Updated row dictionaries, or an empty list if the response has no body.

    Raises:
        ValueError: If the table or either column name is invalid, or the
            response body is not valid JSON.
        requests.RequestException: If the request fails or Supabase returns an
            unsuccessful HTTP status.
    """
    return updateTableFields(session, supabaseUrl, table, rowColumn, rowValue, {column: value}, timeout=timeout)


def updateTableFields(
    session: requests.Session,
    supabaseUrl: str,
    table: str,
    rowColumn: str,
    rowValue: str,
    fields: Mapping[str, Any],
    *,
    columns: str = "*",
    timeout: int = 30,
) -> list[dict[str, Any]]:
    """Patch several fields together, returning the selected columns of the affected rows."""
    if not table or any(character in table for character in "/?#"):
        raise ValueError("table is invalid.")
    if not fields or not columns.strip():
        raise ValueError("fields and columns must not be empty.")
    for columnName in (rowColumn, *fields):
        if not columnName or any(character in columnName for character in "/?#"):
            raise ValueError("column is invalid.")

    response = sendApiRequest(
        session,
        "PATCH",
        f"{supabaseUrl.rstrip('/')}/rest/v1/{table}",
        params={rowColumn: f"eq.{rowValue}", "select": columns},
        jsonData=dict(fields),
        headers={"Prefer": "return=representation"},
        timeout=timeout,
    )
    return response.json() if response.content else []

# PDF storage functions

# Upload PDF bytes to Supabase Storage.
def uploadPdf(
    session: requests.Session,
    supabaseUrl: str,
    pdfBytes: bytes,
    documentId: str,
    *,
    bucket: str = "documents",
    timeout: int = 60,
) -> dict[str, Any]:
    """Upload or replace a document object in Supabase Storage.

    The storage path is ``{documentId}.pdf``. The request uses PDF content
    type and enables upsert. A SHA-256 digest and byte count are computed
    locally and added to dictionary responses; the bytes are not validated as
    a PDF.

    Args:
        session: Authenticated Supabase session.
        supabaseUrl: Base URL of the Supabase project.
        pdfBytes: Non-empty PDF file content.
        documentId: Document identifier used as the storage filename.
        bucket: Supabase Storage bucket name.
        timeout: Request timeout in seconds.

    Returns:
        Decoded Storage response data. Dictionary responses are enriched with
        bucket, path, SHA-256, and size; an empty dictionary is returned when
        the response has no body.

    Raises:
        ValueError: If the document ID or PDF bytes are invalid.
        requests.RequestException: If the request fails or Supabase returns an
            unsuccessful HTTP status.
        ValueError: If a non-empty response body is not valid JSON.
    """
    if not documentId or "/" in documentId or "\\" in documentId:
        raise ValueError("documentId is invalid.")
    if not pdfBytes:
        raise ValueError("pdfBytes must not be empty.")

    sha256 = hashlib.sha256(pdfBytes).hexdigest()
    storagePath = f"{documentId}.pdf"
    response = sendApiRequest(
        session,
        "PUT",
        f"{supabaseUrl.rstrip('/')}/storage/v1/object/{bucket}/{storagePath}",
        data=pdfBytes,
        headers={
            "Content-Type": "application/pdf",
            "x-upsert": "true",
        },
        timeout=timeout,
    )

    result = response.json() if response.content else {}
    if isinstance(result, dict):
        result.update({
            "bucket": bucket,
            "path": storagePath,
            "sha256": sha256,
            "size_bytes": len(pdfBytes),
        })
    return result


# Download a PDF from Supabase Storage.
def downloadPdf(
    session: requests.Session,
    supabaseUrl: str,
    documentId: str,
    *,
    bucket: str = "documents",
    timeout: int = 60,
) -> bytes:
    """Download the Storage object for a document identifier.

    The requested object path is ``{documentId}.pdf`` in the selected bucket.
    The returned content is not parsed or verified as a PDF.

    Args:
        session: Authenticated Supabase session.
        supabaseUrl: Base URL of the Supabase project.
        documentId: Document identifier used as the storage filename.
        bucket: Supabase Storage bucket name.
        timeout: Request timeout in seconds.

    Returns:
        The PDF file content.

    Raises:
        ValueError: If the document ID is invalid.
        requests.RequestException: If the request fails or Supabase returns an
            unsuccessful HTTP status.
    """
    if not documentId or "/" in documentId or "\\" in documentId:
        raise ValueError("documentId is invalid.")

    storagePath = f"{documentId}.pdf"
    response = sendApiRequest(
        session,
        "GET",
        f"{supabaseUrl.rstrip('/')}/storage/v1/object/{bucket}/{storagePath}",
        timeout=timeout,
    )
    return response.content


# Check whether a PDF exists in Supabase Storage without downloading it.
def pdfExists(
    session: requests.Session,
    supabaseUrl: str,
    documentId: str,
    *,
    bucket: str = "documents",
    timeout: int = 60,
) -> bool:
    """Check object availability with a Storage ``HEAD`` request.

    HTTP 400 and 404 responses are interpreted as absence. Other successful
    responses mean the object exists; other failures propagate to the caller.

    Args:
        session: Authenticated Supabase session.
        supabaseUrl: Base URL of the Supabase project.
        documentId: Document identifier used to form the storage object path.
        bucket: Supabase Storage bucket name.
        timeout: Request timeout in seconds.

    Returns:
        ``True`` if the request succeeds, or ``False`` for HTTP 400/404.

    Raises:
        ValueError: If the document ID is invalid.
        requests.HTTPError: If the Storage request fails for another reason.
    """
    if not documentId or "/" in documentId or "\\" in documentId:
        raise ValueError("documentId is invalid.")

    storagePath = f"{documentId}.pdf"
    try:
        sendApiRequest(
            session,
            "HEAD",
            f"{supabaseUrl.rstrip('/')}/storage/v1/object/{bucket}/{storagePath}",
            timeout=timeout,
        )
    except requests.HTTPError as error:
        if error.response is not None and error.response.status_code in (400, 404):
            return False
        raise
    return True


# Delete a PDF from Supabase Storage.
def deletePdf(
    session: requests.Session,
    supabaseUrl: str,
    documentId: str,
    *,
    bucket: str = "documents",
    timeout: int = 60,
) -> list[dict[str, Any]]:
    """Delete a document object from a Supabase Storage bucket.

    The request sends ``{documentId}.pdf`` in the Storage API's ``prefixes``
    list for the selected bucket.

    Args:
        session: Authenticated Supabase session.
        supabaseUrl: Base URL of the Supabase project.
        documentId: Document identifier used as the storage filename.
        bucket: Supabase Storage bucket name.
        timeout: Request timeout in seconds.

    Returns:
        The decoded Storage result list, or an empty list if there is no body
        or the JSON body is not a list.

    Raises:
        ValueError: If the document ID is invalid.
        requests.RequestException: If the request fails or Supabase returns an
            unsuccessful HTTP status.
        ValueError: If a non-empty response body is not valid JSON.
    """
    if not documentId or "/" in documentId or "\\" in documentId:
        raise ValueError("documentId is invalid.")

    storagePath = f"{documentId}.pdf"
    response = sendApiRequest(
        session,
        "DELETE",
        f"{supabaseUrl.rstrip('/')}/storage/v1/object/{bucket}",
        jsonData={"prefixes": [storagePath]},
        headers={"Content-Type": "application/json"},
        timeout=timeout,
    )
    result = response.json() if response.content else []
    return result if isinstance(result, list) else []
