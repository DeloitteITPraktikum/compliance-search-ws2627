"""Supabase REST and Storage API client."""

import hashlib
from collections.abc import Mapping
from typing import Any

import requests

from compliance_search.clients.rest.general_rest_api import sendApiRequest, startSession

PAGE_SIZE = 1000  # Supabase returns at most 1000 rows per request


def createDatabaseSession(apiKey: str) -> requests.Session:
    """Use the same Supabase key for the apikey header and bearer token."""
    return startSession(apiKey, headers={"apikey": apiKey})


def _validateTableName(table: str) -> None:
    if not table or any(character in table for character in "/?#"):
        raise ValueError("table is invalid.")


def insertTableRow(
    session: requests.Session,
    supabaseUrl: str,
    table: str,
    row: Mapping[str, Any],
    *,
    conflictColumn: str | None = None,
    timeout: int = 30,
) -> list[dict[str, Any]]:
    """Insert a row and return its stored representation.

    With conflictColumn, merge on that unique column instead. The row must
    include the conflict column. An empty response yields an empty list.
    """
    _validateTableName(table)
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
    """Read one page with PostgREST filters such as {"status": "eq.active"}.

    Columns use PostgREST select syntax. No ordering is requested.
    Use loadAllRows for results that may span several pages.
    """
    _validateTableName(table)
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


def loadAllRows(
    session: requests.Session,
    supabaseUrl: str,
    table: str,
    *,
    filters: Mapping[str, str] | None = None,
    columns: str = "*",
) -> list[dict[str, Any]]:
    """Read all matching rows, requesting pages until Supabase returns a short page."""
    rows: list[dict[str, Any]] = []
    while True:
        page = searchTableRows(
            session, supabaseUrl, table, filters or {},
            columns=columns, limit=PAGE_SIZE, offset=len(rows),
        )
        rows.extend(page)
        if len(page) < PAGE_SIZE:
            return rows


def deleteTableRow(
    session: requests.Session,
    supabaseUrl: str,
    table: str,
    column: str,
    value: str,
    *,
    timeout: int = 30,
) -> list[dict[str, Any]]:
    """Delete every row matching the equality filter and return the deleted rows."""
    _validateTableName(table)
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
    """Read one field from a unique match.

    Fetch up to two rows to distinguish no match (LookupError) from an
    ambiguous match (ValueError).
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
    """Update every matching row and return the updated rows.

    The caller must choose a unique filter when only one row should change.
    """
    _validateTableName(table)
    for columnName in (rowColumn, column):
        if not columnName or any(character in columnName for character in "/?#"):
            raise ValueError("column is invalid.")

    response = sendApiRequest(
        session,
        "PATCH",
        f"{supabaseUrl.rstrip('/')}/rest/v1/{table}",
        params={rowColumn: f"eq.{rowValue}"},
        jsonData={column: value},
        headers={"Prefer": "return=representation"},
        timeout=timeout,
    )
    return response.json() if response.content else []


def _pdfStoragePath(documentId: str) -> str:
    if not documentId or "/" in documentId or "\\" in documentId:
        raise ValueError("documentId is invalid.")
    return f"{documentId}.pdf"


def uploadPdf(
    session: requests.Session,
    supabaseUrl: str,
    pdfBytes: bytes,
    documentId: str,
    *,
    bucket: str = "documents",
    timeout: int = 60,
) -> dict[str, Any]:
    """Upload or replace a PDF without checking its file format.

    Add the bucket, path, SHA-256 digest and byte count to dictionary responses.
    """
    storagePath = _pdfStoragePath(documentId)
    if not pdfBytes:
        raise ValueError("pdfBytes must not be empty.")

    sha256 = hashlib.sha256(pdfBytes).hexdigest()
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


def downloadPdf(
    session: requests.Session,
    supabaseUrl: str,
    documentId: str,
    *,
    bucket: str = "documents",
    timeout: int = 60,
) -> bytes:
    """Return the stored bytes without parsing or validating the PDF."""
    storagePath = _pdfStoragePath(documentId)

    response = sendApiRequest(
        session,
        "GET",
        f"{supabaseUrl.rstrip('/')}/storage/v1/object/{bucket}/{storagePath}",
        timeout=timeout,
    )
    return response.content


def pdfExists(
    session: requests.Session,
    supabaseUrl: str,
    documentId: str,
    *,
    bucket: str = "documents",
    timeout: int = 60,
) -> bool:
    """Check with HEAD. Treat HTTP 400 and 404 as missing and propagate other errors."""
    storagePath = _pdfStoragePath(documentId)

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


def deletePdf(
    session: requests.Session,
    supabaseUrl: str,
    documentId: str,
    *,
    bucket: str = "documents",
    timeout: int = 60,
) -> list[dict[str, Any]]:
    """Delete one PDF using the Storage prefixes list. Return [] for a non-list response."""
    storagePath = _pdfStoragePath(documentId)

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
