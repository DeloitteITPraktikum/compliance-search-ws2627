import hashlib
from unittest.mock import Mock

import pytest

from compliance_search.ingestion.sync import update_chunks as sync


PDF = b"example PDF content"
URL = "https://example.supabase.co"


@pytest.fixture
def pipeline(monkeypatch):
    metadata = {
        "id": "DOC_EN",
        "status": "active",
        "doc_type": "regulation",
        "sha256": hashlib.sha256(PDF).hexdigest(),
    }

    mocks = {
        "startSession": Mock(),
        "createOpenAIClient": Mock(),
        "loadActiveDocuments": Mock(return_value=[metadata]),
        "loadStoredChunks": Mock(return_value={
            "chunk-1": {"document_id": "DOC_EN", "text_hash": "hash-1"}
        }),
        "downloadPdf": Mock(return_value=PDF),
        "parseDocument": Mock(),
        "chunkDocument": Mock(return_value=[Mock(chunk_id="chunk-1", text_hash="hash-1")]),
        "updateAllChunks": Mock(return_value={
            "documents_failed": 0
        }),
        "updateTableField": Mock(return_value=[{"id": "DOC_EN"}]),
    }

    for name, mock in mocks.items():
        monkeypatch.setattr(sync, name, mock)

    return metadata, mocks


def run():
    return sync.updateChunks(URL, "fake-key", "fake-gateway")


def test_unchanged_document_is_skipped(pipeline):
    metadata, mocks = pipeline
    metadata["chunked_fingerprint"] = sync.processingFingerprint(metadata, [("chunk-1", "hash-1")])

    report = run()

    assert report["documents_skipped"] == 1
    mocks["downloadPdf"].assert_not_called()
    mocks["parseDocument"].assert_not_called()
    mocks["chunkDocument"].assert_not_called()
    mocks["updateTableField"].assert_not_called()
    mocks["updateAllChunks"].assert_called_once()
    assert mocks["updateAllChunks"].call_args.args[-1] == []


def test_new_document_is_processed(pipeline):
    metadata, mocks = pipeline
    mocks["loadStoredChunks"].return_value = {}

    report = run()

    assert report["documents_processed"] == 1
    mocks["downloadPdf"].assert_called_once()
    mocks["parseDocument"].assert_called_once()
    mocks["chunkDocument"].assert_called_once()
    mocks["updateTableField"].assert_called_once()


def test_changed_document_is_processed(pipeline):
    metadata, mocks = pipeline
    metadata["chunked_fingerprint"] = "old-fingerprint"

    report = run()

    assert report["documents_processed"] == 1
    mocks["parseDocument"].assert_called_once()


def test_metadata_change_is_detected(pipeline):
    metadata, mocks = pipeline
    metadata["chunked_fingerprint"] = sync.processingFingerprint(metadata, [("chunk-1", "hash-1")])
    metadata["title"] = "Updated title"

    report = run()

    assert report["documents_processed"] == 1


def test_sync_timestamp_does_not_trigger_processing(pipeline):
    metadata, mocks = pipeline
    metadata["chunked_fingerprint"] = sync.processingFingerprint(metadata, [("chunk-1", "hash-1")])
    metadata["last_synced_at"] = "2026-12-09T12:00:00Z"

    report = run()

    assert report["documents_skipped"] == 1


def test_missing_chunks_trigger_processing(pipeline):
    metadata, mocks = pipeline
    metadata["chunked_fingerprint"] = sync.processingFingerprint(metadata, [("chunk-1", "hash-1")])
    mocks["loadStoredChunks"].return_value = {}

    report = run()

    assert report["documents_processed"] == 1


@pytest.mark.parametrize("stage", [
    "downloadPdf",
    "parseDocument",
    "chunkDocument",
])
def test_processing_failure_is_reported(pipeline, stage):
    metadata, mocks = pipeline
    mocks[stage].side_effect = RuntimeError("Processing failed")

    with pytest.raises(RuntimeError):
        run()

    mocks["updateTableField"].assert_not_called()


def test_storage_failure_does_not_save_fingerprint(pipeline):
    metadata, mocks = pipeline
    mocks["updateAllChunks"].return_value = {
        "documents_failed": 1
    }

    with pytest.raises(RuntimeError):
        run()

    mocks["updateTableField"].assert_not_called()


def test_fingerprint_save_failure_is_reported(pipeline):
    metadata, mocks = pipeline
    mocks["updateTableField"].return_value = []

    with pytest.raises(RuntimeError):
        run()


def test_partially_missing_chunks_trigger_processing(pipeline):
    metadata, mocks = pipeline
    metadata["chunked_fingerprint"] = sync.processingFingerprint(
        metadata,
        [("chunk-1", "hash-1"), ("chunk-2", "hash-2")],
    )

    report = run()

    assert report["documents_processed"] == 1
    mocks["parseDocument"].assert_called_once()


def test_pipeline_version_change_triggers_processing(pipeline, monkeypatch):
    metadata, mocks = pipeline
    metadata["chunked_fingerprint"] = sync.processingFingerprint(
        metadata, [("chunk-1", "hash-1")]
    )
    monkeypatch.setattr(sync, "PIPELINE_VERSION", "next-version")

    report = run()

    assert report["documents_processed"] == 1


def test_invalid_pdf_hash_is_rejected(pipeline):
    metadata, mocks = pipeline
    mocks["downloadPdf"].return_value = b"corrupted PDF"

    with pytest.raises(RuntimeError):
        run()

    mocks["parseDocument"].assert_not_called()
    mocks["updateTableField"].assert_not_called()
