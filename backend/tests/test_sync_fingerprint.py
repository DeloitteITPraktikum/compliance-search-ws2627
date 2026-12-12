from unittest.mock import Mock

import pytest

from compliance_search.clients.rest import database_api
from compliance_search.ingestion.sync import sync_documents as sync


@pytest.mark.parametrize("status", ["active", "deleted"])
def test_metadata_upsert_preserves_indexed_fingerprint(monkeypatch, status):
    metadata = {
        "id": "DOC_EN",
        "status": status,
        "sha256": "unchanged-hash",
        "indexed_fingerprint": None,
        "indexed_chunk_count": None,
    }

    stored = {
        "id": "DOC_EN",
        "indexed_fingerprint": "existing-fingerprint",
        "indexed_chunk_count": 7,
    }

    monkeypatch.setattr(sync, "startSession", Mock())
    monkeypatch.setattr(
        sync, "listDocuments",
        Mock(return_value={"documents": [metadata]})
    )
    monkeypatch.setattr(
        sync, "getTableField",
        Mock(return_value="unchanged-hash")
    )
    monkeypatch.setattr(
        sync, "pdfExists", Mock(return_value=True)
    )
    monkeypatch.setattr(sync, "deletePdf", Mock())

    def upsert(session, url, table, row, **kwargs):
        assert "indexed_fingerprint" not in row
        assert "indexed_chunk_count" not in row
        stored.update(row)
        return [stored]

    monkeypatch.setattr(sync, "insertTableRow", upsert)

    sync.syncDocuments(
        "https://example.invalid",
        "fake-gateway",
        "https://example.invalid",
        "fake-key",
    )

    assert stored["indexed_fingerprint"] == "existing-fingerprint"
    assert stored["indexed_chunk_count"] == 7


def test_indexing_state_is_written_in_one_request(monkeypatch):
    send = Mock()
    send.return_value.json.return_value = [{"id": "DOC_EN"}]
    monkeypatch.setattr(database_api, "sendApiRequest", send)
    state = {"indexed_fingerprint": "new", "indexed_chunk_count": 8}

    rows = database_api.updateTableFields(
        None, "https://example.invalid", "documents", "id", "DOC_EN", state, columns="id"
    )

    assert rows == [{"id": "DOC_EN"}]
    send.assert_called_once_with(
        None, "PATCH", "https://example.invalid/rest/v1/documents",
        params={"id": "eq.DOC_EN", "select": "id"}, jsonData=state,
        headers={"Prefer": "return=representation"}, timeout=30,
    )
