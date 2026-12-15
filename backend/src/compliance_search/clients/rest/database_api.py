"""Supabase REST and Storage API client."""

import hashlib
from collections.abc import Mapping, Sequence
from typing import Any

import requests

from compliance_search.backend_config import (
    DATABASE_BULK_REQUEST_BATCH_SIZE,
    DATABASE_PAGE_SIZE,
    DATABASE_REQUEST_TIMEOUT_SECONDS,
    DOCUMENT_STORAGE_BUCKET,
    STORAGE_REQUEST_TIMEOUT_SECONDS,
)
from compliance_search.clients.rest.general_rest_api import send_api_request, start_session

PAGE_SIZE = DATABASE_PAGE_SIZE  # Supabase returns at most 1000 rows per request
BULK_REQUEST_BATCH_SIZE = DATABASE_BULK_REQUEST_BATCH_SIZE


def create_database_session(apiKey: str) -> requests.Session:
    """Use the same Supabase key for the apikey header and bearer token."""
    return start_session(apiKey, headers={"apikey": apiKey})


def _validate_table_name(table: str) -> None:
    if not table or any(character in table for character in "/?#"):
        raise ValueError("table is invalid.")


def insert_table_row(
    session: requests.Session,
    supabaseUrl: str,
    table: str,
    row: Mapping[str, Any],
    *,
    conflictColumn: str | None = None,
    timeout: int = DATABASE_REQUEST_TIMEOUT_SECONDS,
) -> list[dict[str, Any]]:
    """Insert a row and return its stored representation.

    With conflictColumn, merge on that unique column instead. The row must
    include the conflict column. An empty response yields an empty list.
    """
    _validate_table_name(table)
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

    response = send_api_request(
        session,
        "POST",
        f"{supabaseUrl.rstrip('/')}/rest/v1/{table}",
        params=params,
        jsonData=dict(row),
        headers=headers,
        timeout=timeout,
    )
    return response.json() if response.content else []


def insert_table_rows(
    session: requests.Session,
    supabase_url: str,
    table: str,
    rows: Sequence[Mapping[str, Any]],
    *,
    conflict_column: str | None = None,
    timeout: int = DATABASE_REQUEST_TIMEOUT_SECONDS,
) -> None:
    """Insert or upsert rows in bounded requests without returning row data."""
    _validate_table_name(table)
    if not rows:
        return
    if any(not row for row in rows):
        raise ValueError("rows must not contain empty rows.")
    columns = set(rows[0])
    if any(set(row) != columns for row in rows[1:]):
        raise ValueError("all rows must contain the same columns.")
    if conflict_column is not None and (
        not conflict_column
        or any(character in conflict_column for character in "/?#,")
        or conflict_column not in columns
    ):
        raise ValueError("conflict_column must be present in every row.")

    headers = (
        {"Prefer": "resolution=merge-duplicates,return=minimal"}
        if conflict_column is not None
        else {"Prefer": "return=minimal"}
    )
    params = {"on_conflict": conflict_column} if conflict_column is not None else None
    for start in range(0, len(rows), BULK_REQUEST_BATCH_SIZE):
        batch = rows[start:start + BULK_REQUEST_BATCH_SIZE]
        send_api_request(
            session,
            "POST",
            f"{supabase_url.rstrip('/')}/rest/v1/{table}",
            params=params,
            jsonData=[dict(row) for row in batch],
            headers=headers,
            timeout=timeout,
        )


def search_table_rows(
    session: requests.Session,
    supabaseUrl: str,
    table: str,
    filters: Mapping[str, str],
    *,
    columns: str = "*",
    limit: int | None = None,
    offset: int | None = None,
    timeout: int = DATABASE_REQUEST_TIMEOUT_SECONDS,
) -> list[dict[str, Any]]:
    """Read one page with PostgREST filters such as {"status": "eq.active"}.

    Columns use PostgREST select syntax. No ordering is requested.
    Use load_all_rows for results that may span several pages.
    """
    _validate_table_name(table)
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

    response = send_api_request(
        session,
        "GET",
        f"{supabaseUrl.rstrip('/')}/rest/v1/{table}",
        params=params,
        timeout=timeout,
    )
    return response.json()


def load_all_rows(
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
        page = search_table_rows(
            session, supabaseUrl, table, filters or {},
            columns=columns, limit=PAGE_SIZE, offset=len(rows),
        )
        rows.extend(page)
        if len(page) < PAGE_SIZE:
            return rows


def delete_table_row(
    session: requests.Session,
    supabaseUrl: str,
    table: str,
    column: str,
    value: str,
    *,
    timeout: int = DATABASE_REQUEST_TIMEOUT_SECONDS,
) -> list[dict[str, Any]]:
    """Delete every row matching the equality filter and return the deleted rows."""
    _validate_table_name(table)
    if not column or any(character in column for character in "/?#"):
        raise ValueError("column is invalid.")

    response = send_api_request(
        session,
        "DELETE",
        f"{supabaseUrl.rstrip('/')}/rest/v1/{table}",
        params={column: f"eq.{value}"},
        headers={"Prefer": "return=representation"},
        timeout=timeout,
    )
    return response.json() if response.content else []


def delete_table_rows(
    session: requests.Session,
    supabase_url: str,
    table: str,
    column: str,
    values: Sequence[str],
    *,
    timeout: int = DATABASE_REQUEST_TIMEOUT_SECONDS,
) -> None:
    """Delete rows matching multiple values without returning deleted row data."""
    _validate_table_name(table)
    if not column or any(character in column for character in "/?#,"):
        raise ValueError("column is invalid.")
    if any(not isinstance(value, str) or not value for value in values):
        raise ValueError("values must contain non-empty strings.")
    unique_values = list(dict.fromkeys(values))
    if not unique_values:
        return

    for start in range(0, len(unique_values), BULK_REQUEST_BATCH_SIZE):
        batch = unique_values[start:start + BULK_REQUEST_BATCH_SIZE]
        quoted_values = []
        for value in batch:
            escaped = value.replace("\\", "\\\\").replace('"', '\\"')
            quoted_values.append(f'"{escaped}"')
        in_values = ",".join(quoted_values)
        send_api_request(
            session,
            "DELETE",
            f"{supabase_url.rstrip('/')}/rest/v1/{table}",
            params={column: f"in.({in_values})"},
            headers={"Prefer": "return=minimal"},
            timeout=timeout,
        )


def get_table_field(
    session: requests.Session,
    supabaseUrl: str,
    table: str,
    rowColumn: str,
    rowValue: str,
    column: str,
    *,
    timeout: int = DATABASE_REQUEST_TIMEOUT_SECONDS,
) -> Any:
    """Read one field from a unique match.

    Fetch up to two rows to distinguish no match (LookupError) from an
    ambiguous match (ValueError).
    """
    for columnName in (rowColumn, column):
        if not columnName or any(character in columnName for character in "/?#,"):
            raise ValueError("column is invalid.")

    rows = search_table_rows(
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


def update_table_field(
    session: requests.Session,
    supabaseUrl: str,
    table: str,
    rowColumn: str,
    rowValue: str,
    column: str,
    value: Any,
    *,
    timeout: int = DATABASE_REQUEST_TIMEOUT_SECONDS,
) -> list[dict[str, Any]]:
    """Update every matching row and return the updated rows.

    The caller must choose a unique filter when only one row should change.
    """
    return update_table_fields(
        session, supabaseUrl, table, rowColumn, rowValue, {column: value}, timeout=timeout
    )


def update_table_fields(
    session: requests.Session,
    supabaseUrl: str,
    table: str,
    rowColumn: str,
    rowValue: str,
    fields: Mapping[str, Any],
    *,
    columns: str = "*",
    timeout: int = DATABASE_REQUEST_TIMEOUT_SECONDS,
) -> list[dict[str, Any]]:
    """Patch several fields together, returning the selected columns of the affected rows."""
    _validate_table_name(table)
    if not fields or not columns.strip():
        raise ValueError("fields and columns must not be empty.")
    for column_name in (rowColumn, *fields):
        if not column_name or any(character in column_name for character in "/?#,"):
            raise ValueError("column is invalid.")
    if any(character in columns for character in "?#"):
        raise ValueError("columns is invalid.")

    response = send_api_request(
        session,
        "PATCH",
        f"{supabaseUrl.rstrip('/')}/rest/v1/{table}",
        params={rowColumn: f"eq.{rowValue}", "select": columns},
        jsonData=dict(fields),
        headers={"Prefer": "return=representation"},
        timeout=timeout,
    )
    return response.json() if response.content else []


def _pdf_storage_path(documentId: str) -> str:
    if not documentId or "/" in documentId or "\\" in documentId:
        raise ValueError("documentId is invalid.")
    return f"{documentId}.pdf"


def upload_pdf(
    session: requests.Session,
    supabaseUrl: str,
    pdfBytes: bytes,
    documentId: str,
    *,
    bucket: str = DOCUMENT_STORAGE_BUCKET,
    timeout: int = STORAGE_REQUEST_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Upload or replace a PDF without checking its file format.

    Add the bucket, path, SHA-256 digest and byte count to dictionary responses.
    """
    storagePath = _pdf_storage_path(documentId)
    if not pdfBytes:
        raise ValueError("pdfBytes must not be empty.")

    sha256 = hashlib.sha256(pdfBytes).hexdigest()
    response = send_api_request(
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


def download_pdf(
    session: requests.Session,
    supabaseUrl: str,
    documentId: str,
    *,
    bucket: str = DOCUMENT_STORAGE_BUCKET,
    timeout: int = STORAGE_REQUEST_TIMEOUT_SECONDS,
) -> bytes:
    """Return the stored bytes without parsing or validating the PDF."""
    storagePath = _pdf_storage_path(documentId)

    response = send_api_request(
        session,
        "GET",
        f"{supabaseUrl.rstrip('/')}/storage/v1/object/{bucket}/{storagePath}",
        timeout=timeout,
    )
    return response.content


def pdf_exists(
    session: requests.Session,
    supabaseUrl: str,
    documentId: str,
    *,
    bucket: str = DOCUMENT_STORAGE_BUCKET,
    timeout: int = STORAGE_REQUEST_TIMEOUT_SECONDS,
) -> bool:
    """Check with HEAD. Treat HTTP 400 and 404 as missing and propagate other errors."""
    storagePath = _pdf_storage_path(documentId)

    try:
        send_api_request(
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


def delete_pdf(
    session: requests.Session,
    supabaseUrl: str,
    documentId: str,
    *,
    bucket: str = DOCUMENT_STORAGE_BUCKET,
    timeout: int = STORAGE_REQUEST_TIMEOUT_SECONDS,
) -> list[dict[str, Any]]:
    """Delete one PDF using the Storage prefixes list. Return [] for a non-list response."""
    storagePath = _pdf_storage_path(documentId)

    response = send_api_request(
        session,
        "DELETE",
        f"{supabaseUrl.rstrip('/')}/storage/v1/object/{bucket}",
        jsonData={"prefixes": [storagePath]},
        headers={"Content-Type": "application/json"},
        timeout=timeout,
    )
    result = response.json() if response.content else []
    return result if isinstance(result, list) else []
