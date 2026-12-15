from types import SimpleNamespace
import hashlib
from unittest.mock import Mock

import pytest
import requests

from compliance_search import backend_config
from compliance_search.clients.rest import database_api
from compliance_search.ingestion.indexing import store_chunks
from compliance_search.ingestion.sync import update_chunks as sync
from compliance_search.models import Chunk

URL = "https://example.supabase.co"


def make_chunk(label="Article 5", documentId="32025R0301_EN", textHash="hash-1"):
    return Chunk(
        chunk_id=f"{documentId}#{label}",
        document_id=documentId,
        family_id=documentId.split("_")[0],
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
        embedding_text="Delegated Regulation (EU) 2025/301 | Article 5 | The report shall contain ...",
        chunker_version="2",
        text_hash=textHash,
    )


class FakeDatabase:
    """Stands in for Supabase: tables in memory, no network."""

    def __init__(self, documents=None, chunks=None, failFor=None):
        self.documents = documents or {}  # id -> status
        self.chunks = {chunk.chunk_id: chunk for chunk in (chunks or [])}  # chunk_id -> Chunk
        self.failFor = failFor
        self.embedded = 0
        self.saved_batches = []
        self.deleted_batches = []

    def search(self, session, supabaseUrl, table, filters, *, columns="*", limit=None, offset=None, timeout=30):
        if table == "documents":
            assert filters == {"order": "id.asc"}
            assert columns == "id,status"
            rows = [{"id": documentId, "status": status} for documentId, status in self.documents.items()]
        else:
            assert table == "chunks"
            assert filters == {"order": "chunk_id.asc"}
            rows = [
                chunk.model_dump(include=set(columns.split(",")))
                for chunk in self.chunks.values()
            ]
        return rows[offset:offset + limit]

    def save(self, session, supabase_url, table, rows, *, conflict_column=None, timeout=30):
        assert table == "chunks"
        assert conflict_column == "chunk_id"
        self.saved_batches.append(list(rows))
        for row in rows:
            if row["document_id"] == self.failFor:
                raise requests.HTTPError("insert or update violates foreign key constraint")
            fields = {key: value for key, value in row.items() if key != "embedding_vector"}
            self.chunks[row["chunk_id"]] = Chunk(**fields)

    def patch(self, session, url, table, column, value, fields, *, columns):
        assert (table, column, columns) == ("chunks", "chunk_id", "chunk_id")
        assert "embedding_vector" not in fields
        self.chunks[value] = self.chunks[value].model_copy(update=fields)
        return [{"chunk_id": value}]

    def delete(self, session, supabaseUrl, table, column, value, *, timeout=30):
        assert table == "chunks"
        self.chunks = {
            chunkId: chunk for chunkId, chunk in self.chunks.items()
            if getattr(chunk, column) != value
        }

    def delete_many(self, session, supabase_url, table, column, values, *, timeout=30):
        assert table == "chunks"
        self.deleted_batches.append((column, list(values)))
        values = set(values)
        self.chunks = {
            chunk_id: chunk for chunk_id, chunk in self.chunks.items()
            if getattr(chunk, column) not in values
        }

    def embed(self, client, texts):
        self.embedded += len(texts)
        return [[0.1] * 1024 for _ in texts]


def use_fakes(monkeypatch, database):
    monkeypatch.setattr(database_api, "search_table_rows", database.search)
    monkeypatch.setattr(store_chunks, "insert_table_rows", database.save)
    monkeypatch.setattr(store_chunks, "delete_table_rows", database.delete_many)
    monkeypatch.setattr(store_chunks, "create_embeddings", database.embed)
    monkeypatch.setattr(store_chunks, "update_table_fields", database.patch)


def run(chunks):
    return store_chunks.update_all_chunks(None, URL, None, chunks)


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


def embedding_response(count):
    return SimpleNamespace(data=[
        SimpleNamespace(index=i, embedding=[0.1]) for i in range(count)
    ])


@pytest.mark.parametrize("size, expected", [(None, [150, 150, 150]), ("120", [120, 120, 120, 90])])
def test_indexing_uses_gateway_batch_size(monkeypatch, size, expected):
    if size is not None:
        monkeypatch.setattr(backend_config, "DEFAULT_EMBEDDING_BATCH_SIZE", int(size))
    monkeypatch.setattr(backend_config, "DEFAULT_EMBEDDING_DIMENSIONS", 1)
    client = Mock()
    client.embeddings.create.side_effect = lambda **kwargs: embedding_response(len(kwargs["input"]))
    database = FakeDatabase()
    monkeypatch.setattr(store_chunks, "insert_table_rows", database.save)
    chunks = [make_chunk(f"Article {i}") for i in range(450)]

    store_chunks.update_document(None, URL, client, chunks[0].document_id, chunks, {})

    assert [len(call.kwargs["input"]) for call in client.embeddings.create.call_args_list] == expected
    assert list(database.chunks) == [chunk.chunk_id for chunk in chunks]


def test_later_embedding_failure_leaves_document_untouched(monkeypatch):
    monkeypatch.setattr(backend_config, "DEFAULT_EMBEDDING_BATCH_SIZE", 100)
    monkeypatch.setattr(backend_config, "DEFAULT_EMBEDDING_DIMENSIONS", 1)
    client = Mock()
    client.embeddings.create.side_effect = [
        embedding_response(100),
        RuntimeError("gateway unavailable"),
    ]
    save, delete = Mock(), Mock()
    monkeypatch.setattr(store_chunks, "insert_table_rows", save)
    monkeypatch.setattr(store_chunks, "delete_table_rows", delete)
    chunks = [make_chunk(f"Article {i}") for i in range(101)]
    documentId = chunks[0].document_id
    stored = {"obsolete": {"document_id": documentId, "text_hash": "old"}}

    with pytest.raises(RuntimeError, match="gateway unavailable"):
        store_chunks.update_document(None, URL, client, documentId, chunks, stored)

    save.assert_not_called()
    delete.assert_not_called()


def test_failed_second_upsert_batch_preserves_stale_chunks(monkeypatch):
    chunks = [make_chunk(f"Article {i}") for i in range(3)]
    document_id = chunks[0].document_id
    stored = {"obsolete": {"document_id": document_id}}
    monkeypatch.setattr(store_chunks, "create_embeddings", FakeDatabase().embed)
    monkeypatch.setattr(database_api, "BULK_REQUEST_BATCH_SIZE", 2)
    send = Mock(side_effect=[Mock(), requests.HTTPError("second batch failed")])
    monkeypatch.setattr(database_api, "send_api_request", send)

    with pytest.raises(requests.HTTPError, match="second batch failed"):
        store_chunks.update_document(None, URL, None, document_id, chunks, stored)

    assert [call.args[1] for call in send.call_args_list] == ["POST", "POST"]
    assert [len(call.kwargs["jsonData"]) for call in send.call_args_list] == [2, 1]
    assert all(call.kwargs["params"] == {"on_conflict": "chunk_id"} for call in send.call_args_list)


def test_new_document_stores_all_its_chunks(monkeypatch):
    database = FakeDatabase(documents={"32025R0301_EN": "active"})
    use_fakes(monkeypatch, database)

    report = run([make_chunk("Article 1"), make_chunk("Article 2")])

    assert set(database.chunks) == {"32025R0301_EN#Article 1", "32025R0301_EN#Article 2"}
    assert report["documents_updated"] == 1
    assert report["chunks_stored"] == 2


def test_unchanged_document_is_not_embedded_again(monkeypatch):
    chunk = make_chunk("Article 1")
    database = FakeDatabase(documents={"32025R0301_EN": "active"}, chunks=[chunk])
    use_fakes(monkeypatch, database)

    report = run([chunk])

    assert database.embedded == 0
    assert report["documents_unchanged"] == 1


def test_changed_document_updates_changed_chunks_and_removes_old_ones(monkeypatch):
    kept = make_chunk("Article 1", textHash="same")
    changedOld = make_chunk("Article 2", textHash="old")
    removed = make_chunk("Article 3")
    database = FakeDatabase(documents={"32025R0301_EN": "active"}, chunks=[kept, changedOld, removed])
    use_fakes(monkeypatch, database)
    changedNew = make_chunk("Article 2", textHash="new")

    report = run([kept, changedNew])

    assert set(database.chunks) == {kept.chunk_id, changedNew.chunk_id}
    assert database.chunks[changedNew.chunk_id].text_hash == "new"
    assert database.embedded == 1
    assert len(database.saved_batches) == 1
    assert database.deleted_batches == [("chunk_id", [removed.chunk_id])]
    assert report["chunks_removed"] == 1


def test_all_non_active_documents_lose_all_their_chunks(monkeypatch):
    database = FakeDatabase(
        documents={
            "DELETED_EN": "deleted",
            "OLD_EN": "superseded",
            "REPEALED_EN": "repealed",
            "INACTIVE_EN": "inactive",
            "KEPT_EN": "active",
        },
        chunks=[
            make_chunk("Article 1", "DELETED_EN"),
            make_chunk("Article 1", "OLD_EN"),
            make_chunk("Article 1", "REPEALED_EN"),
            make_chunk("Article 1", "INACTIVE_EN"),
            make_chunk("Article 1", "UNKNOWN_EN"),
            make_chunk("Article 1", "KEPT_EN"),
        ],
    )
    use_fakes(monkeypatch, database)

    report = run([make_chunk("Article 1", "KEPT_EN")])

    assert set(database.chunks) == {"KEPT_EN#Article 1"}
    assert database.deleted_batches == [
        ("document_id", [document_id])
        for document_id in ["DELETED_EN", "INACTIVE_EN", "OLD_EN", "REPEALED_EN", "UNKNOWN_EN"]
    ]
    assert report["documents_removed"] == 5
    assert report["chunks_removed"] == 5


def test_inactive_documents_are_deleted_independently(monkeypatch, capsys):
    database = FakeDatabase(
        documents={"A_EN": "deleted", "B_EN": "inactive", "C_EN": "superseded"},
        chunks=[
            make_chunk(documentId="A_EN"),
            make_chunk(documentId="B_EN"),
            make_chunk(documentId="C_EN"),
        ],
    )
    use_fakes(monkeypatch, database)
    delete = store_chunks.delete_table_rows
    calls = []

    def delete_one(session, supabase_url, table, column, values):
        calls.append(values)
        if values == ["B_EN"]:
            raise RuntimeError("database unavailable")
        delete(session, supabase_url, table, column, values)

    monkeypatch.setattr(store_chunks, "delete_table_rows", delete_one)

    report = run([])

    assert calls == [["A_EN"], ["B_EN"], ["C_EN"]]
    assert set(database.chunks) == {"B_EN#Article 5"}
    assert report["documents_removed"] == 2
    assert report["chunks_removed"] == 2
    assert report["documents_failed"] == 1
    assert "inactive document B_EN" in capsys.readouterr().out


def test_chunks_of_inactive_documents_are_not_stored(monkeypatch):
    database = FakeDatabase(documents={"DELETED_EN": "deleted"})
    use_fakes(monkeypatch, database)

    run([make_chunk("Article 1", "DELETED_EN")])

    assert database.chunks == {}


def test_a_failing_document_keeps_its_old_chunks_and_the_others_continue(monkeypatch, capsys):
    oldChunk = make_chunk("Article 9", "BROKEN_EN")
    database = FakeDatabase(
        documents={"BROKEN_EN": "active", "GOOD_EN": "active"},
        chunks=[oldChunk],
        failFor="BROKEN_EN",
    )
    use_fakes(monkeypatch, database)

    report = run([make_chunk("Article 1", "BROKEN_EN"), make_chunk("Article 1", "GOOD_EN")])

    assert oldChunk.chunk_id in database.chunks  # old version kept, not half deleted
    assert "GOOD_EN#Article 1" in database.chunks
    assert report["documents_failed"] == 1
    assert "BROKEN_EN" in capsys.readouterr().out


def test_stored_rows_are_read_page_by_page(monkeypatch):
    database = FakeDatabase(documents={f"DOC{number}_EN": "active" for number in range(2500)})
    use_fakes(monkeypatch, database)

    assert len(store_chunks.load_document_statuses(None, URL)) == 2500


def test_changed_chunker_version_updates_unchanged_text(monkeypatch):
    old = make_chunk()
    new = old.model_copy(update={"chunker_version": "3"})

    database = FakeDatabase(
        documents={old.document_id: "active"},
        chunks=[old],
    )
    use_fakes(monkeypatch, database)

    report = run([new])

    assert report["documents_updated"] == 1
    assert database.chunks[old.chunk_id].chunker_version == "3"


def test_all_non_active_chunks_removed_without_new_chunks(monkeypatch):
    database = FakeDatabase(
        documents={
            "DELETED_EN": "deleted",
            "OLD_EN": "superseded",
            "REPEALED_EN": "repealed",
        },
        chunks=[
            make_chunk(documentId="DELETED_EN"),
            make_chunk(documentId="OLD_EN"),
            make_chunk(documentId="REPEALED_EN"),
        ],
    )
    use_fakes(monkeypatch, database)

    report = run([])

    assert database.chunks == {}
    assert report["documents_removed"] == 3
    assert report["chunks_removed"] == 3
    assert database.deleted_batches == [
        ("document_id", ["DELETED_EN"]),
        ("document_id", ["OLD_EN"]),
        ("document_id", ["REPEALED_EN"]),
    ]


def sync_fakes(monkeypatch, database, metadata, chunks):
    """Run the actual nightly loop and chunk writes with an in-memory database."""
    use_fakes(monkeypatch, database)
    metadata.setdefault("sha256", hashlib.sha256(b"pdf").hexdigest())
    monkeypatch.setattr(sync, "create_database_session", Mock())
    monkeypatch.setattr(sync, "create_openai_client", Mock())
    monkeypatch.setattr(sync, "load_active_documents", Mock(return_value=[metadata]))
    monkeypatch.setattr(sync, "load_document_statuses", lambda *_: database.documents.copy())
    monkeypatch.setattr(sync, "load_stored_chunks", Mock(wraps=store_chunks.load_stored_chunks))
    monkeypatch.setattr(sync, "download_pdf", Mock(return_value=b"pdf"))
    monkeypatch.setattr(sync, "create_converter", Mock())
    monkeypatch.setattr(sync, "parse_document", Mock())
    monkeypatch.setattr(sync, "chunk_document", Mock(return_value=chunks))
    monkeypatch.setattr(sync, "update_table_fields", Mock(return_value=[{"id": metadata["id"]}]))


@pytest.mark.parametrize("failure", ["short_embedding", "missing_patch_target", "failed_insert"])
def test_failed_writes_do_not_mark_document(monkeypatch, failure):
    chunk = make_chunk()
    database = FakeDatabase(documents={chunk.document_id: "active"})
    metadata = {"id": chunk.document_id, "doc_type": chunk.doc_type}
    sync_fakes(monkeypatch, database, metadata, [chunk])
    if failure == "short_embedding":
        monkeypatch.setattr(store_chunks, "create_embeddings", lambda client, texts: [])
    elif failure == "missing_patch_target":
        database.chunks[chunk.chunk_id] = chunk.model_copy(update={"page_start": 2})
        monkeypatch.setattr(store_chunks, "update_table_fields", Mock(return_value=[]))
    else:
        database.failFor = chunk.document_id

    with pytest.raises(RuntimeError, match="Document or chunk update failed"):
        sync.update_chunks(URL, "fake-key")

    sync.update_table_fields.assert_not_called()
    assert chunk not in database.chunks.values()


def test_sync_repairs_citations_and_missing_chunks_then_skips(monkeypatch):
    first, second = make_chunk("Article 1"), make_chunk("Article 2")
    database = FakeDatabase(documents={first.document_id: "active"})
    metadata = {"id": first.document_id, "doc_type": first.doc_type, "version_date": first.version}
    metadata["sha256"] = hashlib.sha256(b"moved").hexdigest()
    sync_fakes(monkeypatch, database, metadata, [first, second])
    def save(session, url, table, column, value, fields, *, columns):
        assert fields == {"indexed_fingerprint": sync.document_fingerprint(metadata), "indexed_chunk_count": 2}
        metadata.update(fields)
        return [{"id": value}]

    monkeypatch.setattr(sync, "update_table_fields", save)

    def refresh(pdf):
        sync.download_pdf.return_value = pdf
        metadata["sha256"] = hashlib.sha256(pdf).hexdigest()
        return sync.update_chunks(URL, "fake-key")

    assert refresh(b"original")["documents_indexed"] == 1
    assert database.embedded == 2

    metadata["version_date"] = "2026-01-01"
    sync.chunk_document.return_value = [
        c.model_copy(update={"version": metadata["version_date"], "page_start": 4, "page_end": 5})
        for c in (first, second)
    ]
    assert refresh(b"moved")["chunks"]["chunks_stored"] == 2
    assert list(database.chunks.values()) == sync.chunk_document.return_value
    assert database.embedded == 2

    del database.chunks[second.chunk_id]
    assert refresh(b"moved")["chunks"]["chunks_stored"] == 1
    assert list(database.chunks.values()) == sync.chunk_document.return_value
    assert database.embedded == 3

    inactive = make_chunk(documentId="OLD_EN")
    database.documents[inactive.document_id] = "deleted"
    database.chunks[inactive.chunk_id] = inactive
    sync.download_pdf.reset_mock()
    report = refresh(b"moved")
    assert report["documents_skipped"] == 1
    assert report["chunks"]["documents_removed"] == 1
    assert inactive.chunk_id not in database.chunks
    sync.download_pdf.assert_not_called()
