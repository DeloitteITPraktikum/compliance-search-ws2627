"""Verify embedding, storage and recovery from failed chunk writes."""

import hashlib
from unittest.mock import Mock

import pytest
import requests

from compliance_search import backend_config
from compliance_search.clients.rest import database_api
from compliance_search.ingestion.indexing import store_chunks
from compliance_search.models import Chunk

URL = "https://example.supabase.co"


def make_chunk(label="Article 5", document_id="32025R0301_EN", text_hash="hash-1"):
    return Chunk(
        chunk_id=f"{document_id}#{label}",
        document_id=document_id,
        family_id=document_id.split("_")[0],
        version="2024-10-23",
        language="EN",
        doc_type="delegated_regulation",
        unit_type="article",
        label=label,
        title="Content of the reports",
        headings=[],
        page_start=3,
        page_end=4,
        text="The report shall contain ...",
        embedding_text=f"Delegated Regulation (EU) 2025/301 | {label}\nThe report shall contain ...",
        chunker_version="2",
        text_hash=text_hash,
    )


@pytest.fixture
def run_indexing(fake_embedding_client):
    def run(chunks):
        return store_chunks.update_all_chunks(None, URL, fake_embedding_client, chunks)

    return run


def test_read_chunks_reads_every_line_of_every_file(tmp_path):
    first, second = make_chunk("Article 1"), make_chunk("Article 2")
    (tmp_path / "32025R0301_ENChunks.jsonl").write_text(
        first.model_dump_json() + "\n" + second.model_dump_json() + "\n", encoding="utf-8"
    )

    chunks = store_chunks.read_chunks(tmp_path)

    assert [chunk.chunk_id for chunk in chunks] == ["32025R0301_EN#Article 1", "32025R0301_EN#Article 2"]


def test_row_has_one_column_per_chunk_field_plus_the_embedding():
    row = store_chunks.build_row(make_chunk(), [0.1] * 1024)

    assert set(row) == set(Chunk.model_fields) | {"embedding_vector"}
    assert row["chunk_id"] == "32025R0301_EN#Article 5"
    assert len(row["embedding_vector"]) == 1024


@pytest.mark.parametrize("size, expected", [(None, [150, 150, 150]), ("120", [120, 120, 120, 90])])
def test_indexing_uses_gateway_batch_size(
    monkeypatch, size, expected, fake_chunk_database, fake_embedding_client
):
    if size is not None:
        monkeypatch.setattr(backend_config, "DEFAULT_EMBEDDING_BATCH_SIZE", int(size))
    client = fake_embedding_client
    database = fake_chunk_database()
    chunks = [make_chunk(f"Article {i}") for i in range(450)]

    store_chunks.update_document(None, URL, client, chunks[0].document_id, chunks, {})

    assert [len(call.kwargs["input"]) for call in client.embeddings.create.call_args_list] == expected
    assert list(database.chunks) == [chunk.chunk_id for chunk in chunks]


def test_later_embedding_failure_leaves_document_untouched(
    monkeypatch, fake_chunk_database, fake_embedding_client, embedding_response
):
    monkeypatch.setattr(backend_config, "DEFAULT_EMBEDDING_BATCH_SIZE", 100)
    client = fake_embedding_client
    client.embeddings.create.side_effect = [
        embedding_response(100),
        RuntimeError("gateway unavailable"),
    ]
    database = fake_chunk_database()
    chunks = [make_chunk(f"Article {i}") for i in range(101)]
    document_id = chunks[0].document_id
    stored = {"obsolete": {"document_id": document_id, "text_hash": "old"}}

    with pytest.raises(RuntimeError, match="gateway unavailable"):
        store_chunks.update_document(None, URL, client, document_id, chunks, stored)

    assert database.saved_batches == []
    assert database.deleted_batches == []


def test_missing_embedding_prevents_partial_storage(
    fake_chunk_database, fake_embedding_client, embedding_response
):
    chunks = [make_chunk("Article 1"), make_chunk("Article 2")]
    database = fake_chunk_database()
    fake_embedding_client.embeddings.create.side_effect = [embedding_response(1)]

    with pytest.raises(RuntimeError, match="1 vectors for 2 input texts"):
        store_chunks.update_document(None, URL, fake_embedding_client, chunks[0].document_id, chunks, {})

    assert database.saved_batches == []
    assert database.deleted_batches == []


def test_failed_second_upsert_batch_preserves_stale_chunks(monkeypatch, fake_embedding_client):
    chunks = [make_chunk(f"Article {i}") for i in range(3)]
    document_id = chunks[0].document_id
    stored = {"obsolete": {"document_id": document_id}}
    monkeypatch.setattr(database_api, "BULK_REQUEST_BATCH_SIZE", 2)
    send = Mock(side_effect=[Mock(), requests.HTTPError("second batch failed")])
    monkeypatch.setattr(database_api, "send_api_request", send)

    with pytest.raises(requests.HTTPError, match="second batch failed"):
        store_chunks.update_document(None, URL, fake_embedding_client, document_id, chunks, stored)

    assert [call.args[1] for call in send.call_args_list] == ["POST", "POST"]
    assert [len(call.kwargs["jsonData"]) for call in send.call_args_list] == [2, 1]
    assert all(call.kwargs["params"] == {"on_conflict": "chunk_id"} for call in send.call_args_list)


def test_new_document_stores_all_its_chunks(fake_chunk_database, run_indexing):
    database = fake_chunk_database(documents={"32025R0301_EN": "active"})

    report = run_indexing([make_chunk("Article 1"), make_chunk("Article 2")])

    assert set(database.chunks) == {"32025R0301_EN#Article 1", "32025R0301_EN#Article 2"}
    assert report["documents_updated"] == 1
    assert report["chunks_stored"] == 2


def test_unchanged_document_is_not_embedded_again(fake_chunk_database, fake_embedding_client, run_indexing):
    chunk = make_chunk("Article 1")
    fake_chunk_database(documents={"32025R0301_EN": "active"}, chunks=[chunk])

    report = run_indexing([chunk])

    fake_embedding_client.embeddings.create.assert_not_called()
    assert report["documents_unchanged"] == 1


def test_changed_document_updates_changed_chunks_and_removes_old_ones(
    fake_chunk_database, fake_embedding_client, run_indexing
):
    kept = make_chunk("Article 1", text_hash="same")
    changed_old = make_chunk("Article 2", text_hash="old")
    removed = make_chunk("Article 3")
    database = fake_chunk_database(documents={"32025R0301_EN": "active"}, chunks=[kept, changed_old, removed])
    changed_new = make_chunk("Article 2", text_hash="new")

    report = run_indexing([kept, changed_new])

    assert set(database.chunks) == {kept.chunk_id, changed_new.chunk_id}
    assert database.chunks[changed_new.chunk_id].text_hash == "new"
    assert fake_embedding_client.embeddings.create.call_args.kwargs["input"] == [changed_new.embedding_text]
    assert len(database.saved_batches) == 1
    assert database.deleted_batches == [("chunk_id", [removed.chunk_id])]
    assert report["chunks_removed"] == 1


def test_only_deleted_documents_lose_their_chunks(fake_chunk_database, run_indexing):
    database = fake_chunk_database(
        documents={
            "DELETED_EN": "deleted",
            "OLD_EN": "superseded",
            "REPEALED_EN": "repealed",
            "KEPT_EN": "active",
        },
        chunks=[
            make_chunk("Article 1", "DELETED_EN"),
            make_chunk("Article 1", "OLD_EN"),
            make_chunk("Article 1", "REPEALED_EN"),
            make_chunk("Article 1", "KEPT_EN"),
        ],
    )

    report = run_indexing([make_chunk("Article 1", "KEPT_EN")])

    assert set(database.chunks) == {"OLD_EN#Article 1", "REPEALED_EN#Article 1", "KEPT_EN#Article 1"}
    assert database.deleted_batches == [("document_id", ["DELETED_EN"])]
    assert report["documents_removed"] == 1
    assert report["chunks_removed"] == 1


def test_deleted_documents_are_removed_independently(monkeypatch, capsys, fake_chunk_database, run_indexing):
    database = fake_chunk_database(
        documents={"A_EN": "deleted", "B_EN": "deleted", "C_EN": "deleted"},
        chunks=[
            make_chunk(document_id="A_EN"),
            make_chunk(document_id="B_EN"),
            make_chunk(document_id="C_EN"),
        ],
    )
    delete = store_chunks.delete_table_rows
    calls = []

    def delete_one(session, supabase_url, table, column, values):
        calls.append(values)
        if values == ["B_EN"]:
            raise RuntimeError("database unavailable")
        delete(session, supabase_url, table, column, values)

    monkeypatch.setattr(store_chunks, "delete_table_rows", delete_one)

    report = run_indexing([])

    assert calls == [["A_EN"], ["B_EN"], ["C_EN"]]
    assert set(database.chunks) == {"B_EN#Article 5"}
    assert report["documents_removed"] == 2
    assert report["chunks_removed"] == 2
    assert report["documents_failed"] == 1
    assert "deleted document B_EN" in capsys.readouterr().out


@pytest.mark.parametrize("status", ["deleted", "superseded", "repealed"])
def test_chunks_of_inactive_documents_are_not_stored(fake_chunk_database, run_indexing, status):
    database = fake_chunk_database(documents={"OLD_EN": status})

    run_indexing([make_chunk("Article 1", "OLD_EN")])

    assert database.chunks == {}


def test_a_failing_document_keeps_its_old_chunks_and_the_others_continue(
    capsys, fake_chunk_database, run_indexing
):
    old_chunk = make_chunk("Article 9", "BROKEN_EN")
    database = fake_chunk_database(
        documents={"BROKEN_EN": "active", "GOOD_EN": "active"},
        chunks=[old_chunk],
        fail_for="BROKEN_EN",
    )

    report = run_indexing([make_chunk("Article 1", "BROKEN_EN"), make_chunk("Article 1", "GOOD_EN")])

    assert old_chunk.chunk_id in database.chunks  # old version kept, not half deleted
    assert "GOOD_EN#Article 1" in database.chunks
    assert report["documents_failed"] == 1
    assert "BROKEN_EN" in capsys.readouterr().out


def test_stored_rows_are_read_page_by_page(fake_chunk_database):
    fake_chunk_database(documents={f"DOC{number}_EN": "active" for number in range(2500)})

    assert len(store_chunks.load_document_statuses(None, URL)) == 2500


def test_changed_chunker_version_updates_unchanged_text(fake_chunk_database, run_indexing):
    old = make_chunk()
    new = old.model_copy(update={"chunker_version": "3"})

    database = fake_chunk_database(
        documents={old.document_id: "active"},
        chunks=[old],
    )

    report = run_indexing([new])

    assert report["documents_updated"] == 1
    assert database.chunks[old.chunk_id].chunker_version == "3"


def test_only_deleted_chunks_removed_without_new_chunks(fake_chunk_database, run_indexing):
    database = fake_chunk_database(
        documents={
            "DELETED_EN": "deleted",
            "OLD_EN": "superseded",
            "REPEALED_EN": "repealed",
        },
        chunks=[
            make_chunk(document_id="DELETED_EN"),
            make_chunk(document_id="OLD_EN"),
            make_chunk(document_id="REPEALED_EN"),
        ],
    )

    report = run_indexing([])

    assert {chunk.document_id for chunk in database.chunks.values()} == {"OLD_EN", "REPEALED_EN"}
    assert report["documents_removed"] == 1
    assert report["chunks_removed"] == 1
    assert database.deleted_batches == [("document_id", ["DELETED_EN"])]


def sync_fakes(monkeypatch, database, metadata, chunks, client):
    """Run the actual nightly loop and chunk writes with an in-memory database."""
    from compliance_search.ingestion.sync import update_chunks as sync

    metadata.setdefault("sha256", hashlib.sha256(b"pdf").hexdigest())
    monkeypatch.setattr(sync, "create_database_session", Mock())
    monkeypatch.setattr(sync, "create_openai_client", Mock(return_value=client))
    monkeypatch.setattr(sync, "load_active_documents", Mock(return_value=[metadata]))
    monkeypatch.setattr(sync, "load_document_statuses", lambda *_: database.documents.copy())
    monkeypatch.setattr(sync, "load_stored_chunks", Mock(wraps=store_chunks.load_stored_chunks))
    monkeypatch.setattr(sync, "download_pdf", Mock(return_value=b"pdf"))
    monkeypatch.setattr(sync, "create_converter", Mock())
    monkeypatch.setattr(sync, "parse_document", Mock())
    monkeypatch.setattr(sync, "chunk_document", Mock(return_value=chunks))
    monkeypatch.setattr(sync, "update_table_fields", Mock(return_value=[{"id": metadata["id"]}]))
    return sync


@pytest.mark.parametrize("failure", ["short_embedding", "missing_patch_target", "failed_insert"])
def test_failed_writes_do_not_mark_document(monkeypatch, failure, fake_chunk_database, fake_embedding_client):
    chunk = make_chunk()
    database = fake_chunk_database(documents={chunk.document_id: "active"})
    metadata = {"id": chunk.document_id, "doc_type": chunk.doc_type}
    sync = sync_fakes(monkeypatch, database, metadata, [chunk], fake_embedding_client)
    if failure == "short_embedding":
        monkeypatch.setattr(store_chunks, "create_embeddings", lambda client, texts: [])
    elif failure == "missing_patch_target":
        database.chunks[chunk.chunk_id] = chunk.model_copy(update={"page_start": 2})
        monkeypatch.setattr(store_chunks, "update_table_fields", Mock(return_value=[]))
    else:
        database.fail_for = chunk.document_id

    with pytest.raises(RuntimeError, match="Document or chunk update failed"):
        sync.update_chunks(URL, "fake-key")

    sync.update_table_fields.assert_not_called()
    assert chunk not in database.chunks.values()


def test_sync_repairs_citations_and_missing_chunks_then_skips(
    monkeypatch, fake_chunk_database, fake_embedding_client
):
    first, second = make_chunk("Article 1"), make_chunk("Article 2")
    database = fake_chunk_database(documents={first.document_id: "active"})
    metadata = {"id": first.document_id, "doc_type": first.doc_type, "version_date": first.version}
    metadata["sha256"] = hashlib.sha256(b"moved").hexdigest()
    sync = sync_fakes(monkeypatch, database, metadata, [first, second], fake_embedding_client)

    def save(session, url, table, column, value, fields, *, columns):
        assert fields == {"indexed_fingerprint": sync.document_fingerprint(metadata), "indexed_chunk_count": 2}
        metadata.update(fields)
        return [{"id": value}]

    monkeypatch.setattr(sync, "update_table_fields", save)

    def embedded_count():
        return sum(len(call.kwargs["input"]) for call in fake_embedding_client.embeddings.create.call_args_list)

    def refresh(pdf):
        sync.download_pdf.return_value = pdf
        metadata["sha256"] = hashlib.sha256(pdf).hexdigest()
        return sync.update_chunks(URL, "fake-key")

    assert refresh(b"original")["documents_indexed"] == 1
    assert embedded_count() == 2

    metadata["version_date"] = "2026-01-01"
    sync.chunk_document.return_value = [
        c.model_copy(update={"version": metadata["version_date"], "page_start": 4, "page_end": 5})
        for c in (first, second)
    ]
    assert refresh(b"moved")["chunks"]["chunks_stored"] == 2
    assert list(database.chunks.values()) == sync.chunk_document.return_value
    assert embedded_count() == 2

    del database.chunks[second.chunk_id]
    assert refresh(b"moved")["chunks"]["chunks_stored"] == 1
    assert list(database.chunks.values()) == sync.chunk_document.return_value
    assert embedded_count() == 3

    inactive = make_chunk(document_id="OLD_EN")
    database.documents[inactive.document_id] = "deleted"
    database.chunks[inactive.chunk_id] = inactive
    sync.download_pdf.reset_mock()
    report = refresh(b"moved")
    assert report["documents_skipped"] == 1
    assert report["chunks"]["documents_removed"] == 1
    assert inactive.chunk_id not in database.chunks
    sync.download_pdf.assert_not_called()


@pytest.mark.parametrize("status", ["superseded", "repealed"])
def test_nightly_sync_keeps_chunks_when_document_becomes_outdated(
    monkeypatch, fake_chunk_database, fake_embedding_client, status
):
    chunk = make_chunk()
    database = fake_chunk_database(documents={chunk.document_id: "active"})
    metadata = {"id": chunk.document_id, "doc_type": chunk.doc_type}
    sync = sync_fakes(monkeypatch, database, metadata, [chunk], fake_embedding_client)
    sync.update_chunks(URL, "fake-key")
    sync.download_pdf.reset_mock()

    database.documents[chunk.document_id] = status
    # Another active document keeps the run on the fingerprint path.
    other = dict(metadata, id="OTHER_EN", doc_type="unsupported")
    database.documents["OTHER_EN"] = "active"
    sync.load_active_documents.return_value = [other]
    report = sync.update_chunks(URL, "fake-key")

    assert database.chunks == {chunk.chunk_id: chunk}
    assert report["chunks"]["documents_removed"] == 0
    sync.download_pdf.assert_not_called()
