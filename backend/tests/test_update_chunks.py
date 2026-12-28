"""Verify incremental chunk updates and document fingerprints."""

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
        "create_database_session": Mock(),
        "create_openai_client": Mock(),
        "load_active_documents": Mock(return_value=documents),
        "load_document_statuses": Mock(side_effect=lambda *_: {d["id"]: d["status"] for d in documents}),
        "load_stored_chunks": Mock(return_value={"chunk-1": {"document_id": "DOC_EN"}}),
        "download_pdf": Mock(return_value=PDF),
        "create_converter": Mock(),
        "parse_document": Mock(),
        "chunk_document": Mock(return_value=[Mock()]),
        "update_document": Mock(return_value={"stored": 1, "removed": 0}),
        "update_table_fields": Mock(return_value=[{"id": "DOC_EN"}]),
    }
    for name, mock in mocks.items():
        monkeypatch.setattr(sync, name, mock)
    return metadata, SimpleNamespace(**mocks)


def run(*, force=False):
    return sync.update_chunks(URL, "fake-key", "fake-gateway", force=force)


@pytest.mark.parametrize("field", [
    None, "last_synced_at", "updated_at", "corrected_by", "outdated_by", "title", "family_id", "language",
])
def test_unchanged_document_skips_entire_pipeline(pipeline, field):
    metadata, mocks = pipeline
    metadata["indexed_fingerprint"] = sync.document_fingerprint(metadata)
    if field:
        metadata[field] = "changed"

    assert run()["documents_skipped"] == 1
    mocks.create_converter.assert_not_called()
    mocks.download_pdf.assert_not_called()
    mocks.parse_document.assert_not_called()
    mocks.chunk_document.assert_not_called()
    mocks.update_document.assert_not_called()
    mocks.update_table_fields.assert_not_called()


@pytest.mark.parametrize("changes", [
    {"indexed_fingerprint": None}, {"indexed_fingerprint": "old"},
    {"indexed_chunk_count": None}, {"indexed_chunk_count": 0}, {"indexed_chunk_count": 2},
    {"version_date": "2026-01-01"}, {"sha256": None},
])
def test_changed_or_unverified_document_is_indexed(pipeline, changes):
    metadata, mocks = pipeline
    metadata["indexed_fingerprint"] = sync.document_fingerprint(metadata)
    metadata.update(changes)

    report = run()

    assert report["documents_processed"] == report["documents_indexed"] == 1
    mocks.download_pdf.assert_called_once()
    mocks.parse_document.assert_called_once()
    mocks.chunk_document.assert_called_once()
    mocks.update_document.assert_called_once()
    mocks.update_table_fields.assert_called_once()
    assert mocks.update_table_fields.call_args.args[-1] == {
        "indexed_fingerprint": sync.document_fingerprint(metadata), "indexed_chunk_count": 1,
    }


def test_other_supported_document_type_does_not_require_processing(pipeline):
    metadata, _ = pipeline
    metadata["indexed_fingerprint"] = sync.document_fingerprint(metadata)
    metadata["doc_type"] = "guideline"
    assert run()["documents_skipped"] == 1


@pytest.mark.parametrize("previously_indexed", [False, True])
def test_no_stored_chunks_requires_processing(pipeline, previously_indexed):
    metadata, mocks = pipeline
    if previously_indexed:
        metadata["indexed_fingerprint"] = sync.document_fingerprint(metadata)
    mocks.load_stored_chunks.return_value = {}
    assert run()["documents_indexed"] == 1


def test_new_chunker_version_requires_processing(pipeline, monkeypatch):
    metadata, _ = pipeline
    metadata["indexed_fingerprint"] = sync.document_fingerprint(metadata)
    monkeypatch.setattr(sync.chunking, "CHUNKER_VERSION", "next-version")
    assert run()["documents_indexed"] == 1


def test_new_pdf_requires_processing(pipeline):
    metadata, mocks = pipeline
    metadata["indexed_fingerprint"] = sync.document_fingerprint(metadata)
    mocks.download_pdf.return_value = b"changed PDF content"
    metadata["sha256"] = hashlib.sha256(mocks.download_pdf.return_value).hexdigest()
    assert run()["documents_indexed"] == 1


def test_force_reprocesses_unchanged_document(pipeline):
    metadata, mocks = pipeline
    metadata["indexed_fingerprint"] = sync.document_fingerprint(metadata)
    assert run(force=True)["documents_indexed"] == 1
    mocks.parse_document.assert_called_once()


def test_only_changed_documents_share_one_converter(pipeline):
    metadata, mocks = pipeline
    metadata["indexed_fingerprint"] = sync.document_fingerprint(metadata)
    mocks.load_active_documents.return_value.extend([
        dict(metadata, id="SECOND_EN", version_date="2026-01-01"), dict(metadata, id="THIRD_EN"),
    ])
    mocks.load_stored_chunks.return_value["chunk-2"] = {"document_id": "SECOND_EN"}

    report = run()

    assert report["documents_skipped"] == 1
    assert report["documents_indexed"] == 2
    assert [c.args[-1] for c in mocks.download_pdf.call_args_list] == ["SECOND_EN", "THIRD_EN"]
    mocks.create_converter.assert_called_once()
    calls = mocks.parse_document.call_args_list
    assert len(calls) == 2
    assert all(c.kwargs["converter"] is mocks.create_converter.return_value for c in calls)


@pytest.mark.parametrize("stage", ["download_pdf", "parse_document", "chunk_document", "update_document"])
def test_failed_document_is_not_marked_and_next_document_continues(pipeline, stage):
    metadata, mocks = pipeline
    mocks.load_active_documents.return_value.append(dict(metadata, id="SECOND_EN"))
    operation = getattr(mocks, stage)
    operation.side_effect = [RuntimeError("failed"), operation.return_value]

    with pytest.raises(RuntimeError, match="Document or chunk update failed"):
        run()

    mocks.update_table_fields.assert_called_once()
    assert mocks.update_table_fields.call_args.args[-2] == "SECOND_EN"


def test_empty_result_cannot_delete_existing_chunks(pipeline):
    _, mocks = pipeline
    mocks.chunk_document.return_value = []
    with pytest.raises(RuntimeError):
        run()
    mocks.update_document.assert_not_called()
    mocks.update_table_fields.assert_not_called()


def test_invalid_pdf_hash_is_rejected(pipeline):
    _, mocks = pipeline
    mocks.download_pdf.return_value = b"corrupted PDF"
    with pytest.raises(RuntimeError):
        run()
    mocks.parse_document.assert_not_called()
    mocks.update_table_fields.assert_not_called()


def test_fingerprint_save_failure_is_reported(pipeline):
    _, mocks = pipeline
    mocks.update_table_fields.return_value = []
    with pytest.raises(RuntimeError):
        run()
    mocks.update_document.assert_called_once()


def test_fingerprint_saved_before_next_download(pipeline):
    metadata, mocks = pipeline
    mocks.load_active_documents.return_value.append(dict(metadata, id="SECOND_EN"))
    events = Mock()
    events.attach_mock(mocks.download_pdf, "download")
    events.attach_mock(mocks.update_document, "store")
    events.attach_mock(mocks.update_table_fields, "mark")
    mocks.download_pdf.side_effect = [PDF, RuntimeError("unavailable")]

    with pytest.raises(RuntimeError):
        run()

    assert [name for name, _, _ in events.mock_calls] == ["download", "store", "mark", "download"]
    assert mocks.update_table_fields.call_args.args[-2] == metadata["id"]


def test_force_skips_unsupported_documents(pipeline):
    metadata, mocks = pipeline
    metadata["doc_type"] = "unsupported"
    assert run(force=True)["documents_unsupported"] == 1
    mocks.download_pdf.assert_not_called()
    mocks.update_table_fields.assert_not_called()


def test_force_storage_failure_preserves_fingerprint(pipeline):
    metadata, mocks = pipeline
    metadata["indexed_fingerprint"] = sync.document_fingerprint(metadata)
    mocks.update_document.side_effect = RuntimeError("storage unavailable")
    with pytest.raises(RuntimeError):
        run(force=True)
    mocks.update_table_fields.assert_not_called()


@pytest.fixture
def document_sync(monkeypatch):
    settings = SimpleNamespace(docsUrl=URL, gatewayKey="key", supabaseUrl=URL, supabaseApiKey="key")
    monkeypatch.setattr(refresh, "load_document_api_settings", lambda: settings)
    monkeypatch.setattr(refresh, "load_database_api_settings", lambda: settings)
    sync_documents = Mock(return_value={})
    monkeypatch.setattr(refresh, "sync_documents", sync_documents)
    return sync_documents


def test_second_nightly_refresh_skips_unchanged_document(pipeline, document_sync):
    metadata, mocks = pipeline
    refresh.refresh_search_data()
    metadata.update(mocks.update_table_fields.call_args.args[-1])
    refresh.refresh_search_data()

    assert document_sync.call_count == 2
    mocks.download_pdf.assert_called_once()
    mocks.parse_document.assert_called_once()
    mocks.chunk_document.assert_called_once()
    mocks.update_document.assert_called_once()
    mocks.update_table_fields.assert_called_once()


@pytest.mark.parametrize("argv, expected", [([], False), (["--force"], True)])
@pytest.mark.parametrize("module", [sync, refresh])
def test_cli_force(monkeypatch, document_sync, module, argv, expected):
    monkeypatch.setenv("SUPABASE_API_KEY", "key")
    monkeypatch.setenv("GATEWAY_KEY", "key")
    update = Mock(return_value={})
    monkeypatch.setattr(module, "update_chunks", update)
    assert module.main(argv) in (None, 0)
    update.assert_called_once()
    assert update.call_args.kwargs["force"] is expected
