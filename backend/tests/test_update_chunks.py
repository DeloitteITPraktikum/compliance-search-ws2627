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

    def store(session, url, client, chunks, *, documentBatches, onDocumentStored):
        report = mocks["updateAllChunks"].return_value
        for documentId, documentChunks in documentBatches:
            if not report["documents_failed"] and documentChunks:
                onDocumentStored(documentId)
        return report

    mocks["updateAllChunks"].side_effect = store

    for name, mock in mocks.items():
        monkeypatch.setattr(sync, name, mock)

    return metadata, mocks


def run():
    return sync.updateChunks(URL, "fake-key", "fake-gateway")


def test_unchanged_document_is_skipped(pipeline):
    metadata, mocks = pipeline
    metadata["indexed_fingerprint"] = sync.documentFingerprint(metadata)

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
    metadata["indexed_fingerprint"] = "old-fingerprint"

    report = run()

    assert report["documents_processed"] == 1
    mocks["parseDocument"].assert_called_once()


def test_metadata_change_is_detected(pipeline):
    metadata, mocks = pipeline
    metadata["indexed_fingerprint"] = sync.documentFingerprint(metadata)
    metadata["title"] = "Updated title"

    report = run()

    assert report["documents_processed"] == 1


def test_sync_timestamp_does_not_trigger_processing(pipeline):
    metadata, mocks = pipeline
    metadata["indexed_fingerprint"] = sync.documentFingerprint(metadata)
    metadata["last_synced_at"] = "2026-12-09T12:00:00Z"

    report = run()

    assert report["documents_skipped"] == 1


def test_missing_chunks_trigger_processing(pipeline):
    metadata, mocks = pipeline
    metadata["indexed_fingerprint"] = sync.documentFingerprint(metadata)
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



def test_pipeline_version_change_triggers_processing(pipeline, monkeypatch):
    metadata, mocks = pipeline
    metadata["indexed_fingerprint"] = sync.documentFingerprint(metadata)
    monkeypatch.setattr(sync.chunking, "CHUNKER_VERSION", "next-version")

    report = run()

    assert report["documents_processed"] == 1


def test_invalid_pdf_hash_is_rejected(pipeline):
    metadata, mocks = pipeline
    mocks["downloadPdf"].return_value = b"corrupted PDF"

    with pytest.raises(RuntimeError):
        run()

    mocks["parseDocument"].assert_not_called()
    mocks["updateTableField"].assert_not_called()


@pytest.mark.parametrize("field", ["corrected_by", "outdated_by"])
def test_irrelevant_metadata_does_not_trigger_processing(pipeline, field):
    metadata, mocks = pipeline
    metadata["indexed_fingerprint"] = sync.documentFingerprint(metadata)
    metadata[field] = "OTHER_DOCUMENT"

    report = run()

    assert report["documents_skipped"] == 1
    mocks["downloadPdf"].assert_not_called()
    mocks["parseDocument"].assert_not_called()


def test_pdf_hash_change_triggers_processing(pipeline):
    metadata, mocks = pipeline
    metadata["indexed_fingerprint"] = sync.documentFingerprint(metadata)

    newPdf = b"changed PDF content"
    metadata["sha256"] = hashlib.sha256(newPdf).hexdigest()
    mocks["downloadPdf"].return_value = newPdf

    report = run()

    assert report["documents_processed"] == 1
    mocks["parseDocument"].assert_called_once()


def test_second_run_skips_unchanged_document(pipeline):
    metadata, mocks = pipeline

    first = run()
    assert first["documents_processed"] == 1

    metadata["indexed_fingerprint"] = (
        mocks["updateTableField"].call_args.args[-1]
    )

    for name in ("downloadPdf", "parseDocument", "chunkDocument"):
        mocks[name].reset_mock()

    second = run()

    assert second["documents_skipped"] == 1
    assert second["documents_processed"] == 0
    mocks["downloadPdf"].assert_not_called()
    mocks["parseDocument"].assert_not_called()
    mocks["chunkDocument"].assert_not_called()


def test_only_successful_document_gets_fingerprint(pipeline):
    metadata, mocks = pipeline

    bad = dict(metadata, id="BAD_EN")
    mocks["loadActiveDocuments"].return_value = [metadata, bad]

    def store(session, url, client, chunks, *, documentBatches, onDocumentStored):
        for documentId, _ in documentBatches:
            if documentId == metadata["id"]:
                onDocumentStored(documentId)
        return {"documents_failed": 1}

    mocks["updateAllChunks"].side_effect = store

    with pytest.raises(RuntimeError):
        run()

    mocks["updateTableField"].assert_called_once()
    assert mocks["updateTableField"].call_args.args[-3] == metadata["id"]
    assert mocks["updateTableField"].call_args.args[-2] == "indexed_fingerprint"


def test_only_changed_document_is_processed(pipeline):
    metadata, mocks = pipeline

    metadata["indexed_fingerprint"] = sync.documentFingerprint(metadata)

    changed = dict(metadata, id="CHANGED_EN")
    changed["title"] = "Updated document"

    mocks["loadActiveDocuments"].return_value = [metadata, changed]

    def store(session, url, client, chunks, *, documentBatches, onDocumentStored):
        for documentId, _ in documentBatches:
            assert documentId == "CHANGED_EN"
            onDocumentStored(documentId)
        return {"documents_failed": 0}

    mocks["updateAllChunks"].side_effect = store

    report = run()

    assert report["documents_skipped"] == 1
    assert report["documents_processed"] == 1
    mocks["downloadPdf"].assert_called_once()
    assert mocks["downloadPdf"].call_args.args[-1] == "CHANGED_EN"
    mocks["parseDocument"].assert_called_once()


def test_refresh_search_data_twice(pipeline, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from compliance_search.ingestion.sync import refresh_search_data as refresh

    metadata, mocks = pipeline

    monkeypatch.setattr(
        refresh, "loadDocumentApiSettings",
        lambda: SimpleNamespace(
            docsUrl="https://example.invalid",
            gatewayKey="test-key",
        ),
    )
    monkeypatch.setattr(
        refresh, "loadDatabaseApiSettings",
        lambda: SimpleNamespace(
            supabaseUrl="https://example.invalid",
            supabaseApiKey="test-key",
        ),
    )

    document_sync = Mock(return_value={})
    monkeypatch.setattr(refresh, "syncDocuments", document_sync)
    monkeypatch.setattr(refresh, "updateChunks", sync.updateChunks)

    refresh.refreshSearchData()

    mocks["downloadPdf"].assert_called_once()
    mocks["parseDocument"].assert_called_once()

    metadata["indexed_fingerprint"] = (
        mocks["updateTableField"].call_args.args[-1]
    )

    for name in ("downloadPdf", "parseDocument", "chunkDocument"):
        mocks[name].reset_mock()

    refresh.refreshSearchData()

    assert document_sync.call_count == 2
    mocks["downloadPdf"].assert_not_called()
    mocks["parseDocument"].assert_not_called()
    mocks["chunkDocument"].assert_not_called()

    print("DEL-115: SECOND RUN PASSED")
    print("PDF downloads: 0")
    print("Docling calls: 0")
    print("Chunking calls: 0")


def test_fingerprint_saved_before_next_download(pipeline):
    metadata, mocks = pipeline
    second = dict(metadata, id="SECOND_EN")
    mocks["loadActiveDocuments"].return_value = [metadata, second]

    observed = []

    def download(session, url, documentId):
        if documentId == second["id"]:
            observed.extend(mocks["updateTableField"].call_args_list)
            raise RuntimeError("Second PDF cannot be downloaded")
        return PDF

    mocks["downloadPdf"].side_effect = download

    with pytest.raises(RuntimeError, match="Document or chunk update failed"):
        run()

    mocks["updateTableField"].assert_called_once()
    assert len(observed) == 1
    assert observed[0].args[-3] == metadata["id"]


def test_force_reprocesses_unchanged_document(pipeline):
    metadata, mocks = pipeline
    metadata["indexed_fingerprint"] = sync.documentFingerprint(metadata)

    report = sync.updateChunks(
        URL, "fake-key", "fake-gateway", force=True
    )

    assert report["documents_processed"] == 1
    assert report["documents_indexed"] == 1
    assert report["documents_skipped"] == 0
    mocks["downloadPdf"].assert_called_once()
    mocks["parseDocument"].assert_called_once()
    mocks["chunkDocument"].assert_called_once()
    mocks["updateTableField"].assert_called_once()


def test_force_does_not_process_unsupported_documents(pipeline):
    metadata, mocks = pipeline
    metadata["doc_type"] = "unsupported-test-type"

    report = sync.updateChunks(
        URL, "fake-key", "fake-gateway", force=True
    )

    assert report["documents_unsupported"] == 1
    assert report["documents_processed"] == 0
    mocks["downloadPdf"].assert_not_called()
    mocks["updateTableField"].assert_not_called()


def test_force_storage_failure_preserves_fingerprint(pipeline):
    metadata, mocks = pipeline
    metadata["indexed_fingerprint"] = sync.documentFingerprint(metadata)
    mocks["updateAllChunks"].return_value = {"documents_failed": 1}

    with pytest.raises(RuntimeError):
        sync.updateChunks(
            URL, "fake-key", "fake-gateway", force=True
        )

    mocks["updateTableField"].assert_not_called()


@pytest.mark.parametrize("argv, expected", [
    ([], False),
    (["--force"], True),
])
def test_update_chunks_cli_force(monkeypatch, argv, expected):
    monkeypatch.setenv("SUPABASE_URL", URL)
    monkeypatch.setenv("SUPABASE_API_KEY", "fake-key")
    monkeypatch.setenv("GATEWAY_KEY", "fake-gateway")

    update = Mock(return_value={})
    monkeypatch.setattr(sync, "updateChunks", update)

    assert sync.main(argv) == 0
    assert update.call_args.kwargs["force"] is expected


@pytest.mark.parametrize("argv, expected", [
    ([], False),
    (["--force"], True),
])
def test_refresh_cli_force(monkeypatch, argv, expected):
    from types import SimpleNamespace
    from compliance_search.ingestion.sync import refresh_search_data as refresh

    monkeypatch.setattr(
        refresh, "loadDocumentApiSettings",
        lambda: SimpleNamespace(
            docsUrl="https://example.invalid",
            gatewayKey="fake-key",
        ),
    )
    monkeypatch.setattr(
        refresh, "loadDatabaseApiSettings",
        lambda: SimpleNamespace(
            supabaseUrl=URL,
            supabaseApiKey="fake-key",
        ),
    )

    monkeypatch.setattr(
        refresh, "syncDocuments", Mock(return_value={})
    )

    update = Mock(return_value={})
    monkeypatch.setattr(refresh, "updateChunks", update)

    refresh.main(argv)

    assert update.call_args.kwargs["force"] is expected
