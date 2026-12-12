import hashlib
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from compliance_search.ingestion.sync import refresh_search_data as refresh
from compliance_search.ingestion.sync import update_chunks as sync

PDF = b"example PDF content"
URL = "https://example.supabase.co"


@pytest.fixture
def pipeline(monkeypatch):
    metadata = {
        "id": "DOC_EN", "status": "active", "doc_type": "regulation",
        "sha256": hashlib.sha256(PDF).hexdigest(), "indexed_chunk_count": 1,
    }
    documents = [metadata]
    mocks = {
        "startSession": Mock(),
        "createOpenAIClient": Mock(),
        "loadActiveDocuments": Mock(return_value=documents),
        "loadDocumentStatuses": Mock(side_effect=lambda *_: {d["id"]: d["status"] for d in documents}),
        "loadStoredChunks": Mock(return_value={"chunk-1": {"document_id": "DOC_EN"}}),
        "downloadPdf": Mock(return_value=PDF),
        "create_converter": Mock(),
        "parseDocument": Mock(),
        "chunkDocument": Mock(return_value=[Mock()]),
        "updateDocument": Mock(return_value={"stored": 1, "removed": 0}),
        "updateTableFields": Mock(return_value=[{"id": "DOC_EN"}]),
    }
    for name, mock in mocks.items():
        monkeypatch.setattr(sync, name, mock)
    return metadata, SimpleNamespace(**mocks)


def run(*, force=False):
    return sync.updateChunks(URL, "fake-key", "fake-gateway", force=force)


@pytest.mark.parametrize("field", [None, "last_synced_at", "corrected_by", "outdated_by"])
def test_unchanged_document_skips_entire_pipeline(pipeline, field):
    metadata, mocks = pipeline
    metadata["indexed_fingerprint"] = sync.documentFingerprint(metadata)
    if field:
        metadata[field] = "changed"

    assert run()["documents_skipped"] == 1
    mocks.create_converter.assert_not_called()
    mocks.downloadPdf.assert_not_called()
    mocks.parseDocument.assert_not_called()
    mocks.chunkDocument.assert_not_called()
    mocks.updateDocument.assert_not_called()
    mocks.updateTableFields.assert_not_called()


@pytest.mark.parametrize("changes", [
    {"indexed_fingerprint": None}, {"indexed_fingerprint": "old"},
    {"indexed_chunk_count": None}, {"indexed_chunk_count": 0}, {"indexed_chunk_count": 2},
    {"title": "New title"}, {"family_id": "new"}, {"language": "DE"},
    {"version_date": "2026-01-01"}, {"doc_type": "guideline"}, {"sha256": None},
])
def test_changed_or_unverified_document_is_indexed(pipeline, changes):
    metadata, mocks = pipeline
    metadata["indexed_fingerprint"] = sync.documentFingerprint(metadata)
    metadata.update(changes)

    report = run()

    assert report["documents_processed"] == report["documents_indexed"] == 1
    mocks.downloadPdf.assert_called_once()
    mocks.parseDocument.assert_called_once()
    mocks.chunkDocument.assert_called_once()
    mocks.updateDocument.assert_called_once()
    mocks.updateTableFields.assert_called_once()
    assert mocks.updateTableFields.call_args.args[-1] == {
        "indexed_fingerprint": sync.documentFingerprint(metadata), "indexed_chunk_count": 1,
    }


@pytest.mark.parametrize("previously_indexed", [False, True])
def test_no_stored_chunks_requires_processing(pipeline, previously_indexed):
    metadata, mocks = pipeline
    if previously_indexed:
        metadata["indexed_fingerprint"] = sync.documentFingerprint(metadata)
    mocks.loadStoredChunks.return_value = {}
    assert run()["documents_indexed"] == 1


def test_new_chunker_version_requires_processing(pipeline, monkeypatch):
    metadata, _ = pipeline
    metadata["indexed_fingerprint"] = sync.documentFingerprint(metadata)
    monkeypatch.setattr(sync.chunking, "CHUNKER_VERSION", "next-version")
    assert run()["documents_indexed"] == 1


def test_new_pdf_requires_processing(pipeline):
    metadata, mocks = pipeline
    metadata["indexed_fingerprint"] = sync.documentFingerprint(metadata)
    mocks.downloadPdf.return_value = b"changed PDF content"
    metadata["sha256"] = hashlib.sha256(mocks.downloadPdf.return_value).hexdigest()
    assert run()["documents_indexed"] == 1


def test_force_reprocesses_unchanged_document(pipeline):
    metadata, mocks = pipeline
    metadata["indexed_fingerprint"] = sync.documentFingerprint(metadata)
    assert run(force=True)["documents_indexed"] == 1
    mocks.parseDocument.assert_called_once()


def test_only_changed_documents_share_one_converter(pipeline):
    metadata, mocks = pipeline
    metadata["indexed_fingerprint"] = sync.documentFingerprint(metadata)
    mocks.loadActiveDocuments.return_value.extend([
        dict(metadata, id="SECOND_EN", title="Updated"), dict(metadata, id="THIRD_EN"),
    ])
    mocks.loadStoredChunks.return_value["chunk-2"] = {"document_id": "SECOND_EN"}

    report = run()

    assert report["documents_skipped"] == 1
    assert report["documents_indexed"] == 2
    assert [c.args[-1] for c in mocks.downloadPdf.call_args_list] == ["SECOND_EN", "THIRD_EN"]
    mocks.create_converter.assert_called_once()
    calls = mocks.parseDocument.call_args_list
    assert len(calls) == 2
    assert all(c.kwargs["converter"] is mocks.create_converter.return_value for c in calls)


@pytest.mark.parametrize("stage", ["downloadPdf", "parseDocument", "chunkDocument", "updateDocument"])
def test_failed_document_is_not_marked_and_next_document_continues(pipeline, stage):
    metadata, mocks = pipeline
    mocks.loadActiveDocuments.return_value.append(dict(metadata, id="SECOND_EN"))
    operation = getattr(mocks, stage)
    operation.side_effect = [RuntimeError("failed"), operation.return_value]

    with pytest.raises(RuntimeError, match="Document or chunk update failed"):
        run()

    mocks.updateTableFields.assert_called_once()
    assert mocks.updateTableFields.call_args.args[-2] == "SECOND_EN"


def test_empty_result_cannot_delete_existing_chunks(pipeline):
    _, mocks = pipeline
    mocks.chunkDocument.return_value = []
    with pytest.raises(RuntimeError):
        run()
    mocks.updateDocument.assert_not_called()
    mocks.updateTableFields.assert_not_called()


def test_invalid_pdf_hash_is_rejected(pipeline):
    _, mocks = pipeline
    mocks.downloadPdf.return_value = b"corrupted PDF"
    with pytest.raises(RuntimeError):
        run()
    mocks.parseDocument.assert_not_called()
    mocks.updateTableFields.assert_not_called()


def test_fingerprint_save_failure_is_reported(pipeline):
    _, mocks = pipeline
    mocks.updateTableFields.return_value = []
    with pytest.raises(RuntimeError):
        run()
    mocks.updateDocument.assert_called_once()


def test_fingerprint_saved_before_next_download(pipeline):
    metadata, mocks = pipeline
    mocks.loadActiveDocuments.return_value.append(dict(metadata, id="SECOND_EN"))
    events = Mock()
    events.attach_mock(mocks.downloadPdf, "download")
    events.attach_mock(mocks.updateDocument, "store")
    events.attach_mock(mocks.updateTableFields, "mark")
    mocks.downloadPdf.side_effect = [PDF, RuntimeError("unavailable")]

    with pytest.raises(RuntimeError):
        run()

    assert [name for name, _, _ in events.mock_calls] == ["download", "store", "mark", "download"]
    assert mocks.updateTableFields.call_args.args[-2] == metadata["id"]


def test_force_skips_unsupported_documents(pipeline):
    metadata, mocks = pipeline
    metadata["doc_type"] = "unsupported"
    assert run(force=True)["documents_unsupported"] == 1
    mocks.downloadPdf.assert_not_called()
    mocks.updateTableFields.assert_not_called()


def test_force_storage_failure_preserves_fingerprint(pipeline):
    metadata, mocks = pipeline
    metadata["indexed_fingerprint"] = sync.documentFingerprint(metadata)
    mocks.updateDocument.side_effect = RuntimeError("storage unavailable")
    with pytest.raises(RuntimeError):
        run(force=True)
    mocks.updateTableFields.assert_not_called()


@pytest.fixture
def document_sync(monkeypatch):
    settings = SimpleNamespace(docsUrl=URL, gatewayKey="key", supabaseUrl=URL, supabaseApiKey="key")
    monkeypatch.setattr(refresh, "loadDocumentApiSettings", lambda: settings)
    monkeypatch.setattr(refresh, "loadDatabaseApiSettings", lambda: settings)
    sync_documents = Mock(return_value={})
    monkeypatch.setattr(refresh, "syncDocuments", sync_documents)
    return sync_documents


def test_second_nightly_refresh_skips_unchanged_document(pipeline, document_sync):
    metadata, mocks = pipeline
    refresh.refreshSearchData()
    metadata.update(mocks.updateTableFields.call_args.args[-1])
    refresh.refreshSearchData()

    assert document_sync.call_count == 2
    mocks.downloadPdf.assert_called_once()
    mocks.parseDocument.assert_called_once()
    mocks.chunkDocument.assert_called_once()
    mocks.updateDocument.assert_called_once()
    mocks.updateTableFields.assert_called_once()


@pytest.mark.parametrize("argv, expected", [([], False), (["--force"], True)])
@pytest.mark.parametrize("module", [sync, refresh])
def test_cli_force(monkeypatch, document_sync, module, argv, expected):
    monkeypatch.setenv("SUPABASE_URL", URL)
    monkeypatch.setenv("SUPABASE_API_KEY", "key")
    monkeypatch.setenv("GATEWAY_KEY", "key")
    update = Mock(return_value={})
    monkeypatch.setattr(module, "updateChunks", update)
    assert module.main(argv) in (None, 0)
    update.assert_called_once()
    assert update.call_args.kwargs["force"] is expected
