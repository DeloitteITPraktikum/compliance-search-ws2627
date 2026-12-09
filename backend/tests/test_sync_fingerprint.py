from unittest.mock import Mock

import pytest

from compliance_search.ingestion.sync import sync_documents as sync


@pytest.mark.parametrize("status", ["active", "deleted"])
def test_metadata_upsert_preserves_indexed_fingerprint(monkeypatch, status):
    metadata = {
        "id": "DOC_EN",
        "status": status,
        "sha256": "unchanged-hash",
        "indexed_fingerprint": None,
    }

    stored = {
        "id": "DOC_EN",
        "indexed_fingerprint": "existing-fingerprint",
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
