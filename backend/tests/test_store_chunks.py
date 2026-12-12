from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import requests

from compliance_search.clients.rest import database_api
from compliance_search.ingestion.indexing import store_chunks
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

    def search(self, session, supabaseUrl, table, filters, *, columns="*", limit=None, offset=None, timeout=30):
        assert filters == {}
        if table == "documents":
            assert columns == "id,status"
            rows = [{"id": documentId, "status": status} for documentId, status in self.documents.items()]
        else:
            assert table == "chunks"
            assert columns == "chunk_id,document_id,text_hash"
            rows = [
                {"chunk_id": chunk.chunk_id, "document_id": chunk.document_id, "text_hash": chunk.text_hash}
                for chunk in self.chunks.values()
            ]
        return rows[offset:offset + limit]

    def insert(self, session, supabaseUrl, table, row, *, conflictColumn=None, timeout=30):
        assert table == "chunks"
        assert conflictColumn == "chunk_id"
        if row["document_id"] == self.failFor:
            raise requests.HTTPError("insert or update violates foreign key constraint")
        fields = {key: value for key, value in row.items() if key != "embedding_vector"}
        self.chunks[row["chunk_id"]] = Chunk(**fields)
        return [row]

    def delete(self, session, supabaseUrl, table, column, value, *, timeout=30):
        assert table == "chunks"
        self.chunks = {
            chunkId: chunk for chunkId, chunk in self.chunks.items()
            if getattr(chunk, column) != value
        }

    def embed(self, client, texts):
        self.embedded += len(texts)
        return [[0.1] * 1024 for _ in texts]


def use_fakes(monkeypatch, database):
    monkeypatch.setattr(database_api, "search_table_rows", database.search)
    monkeypatch.setattr(store_chunks, "insert_table_row", database.insert)
    monkeypatch.setattr(store_chunks, "delete_table_row", database.delete)
    monkeypatch.setattr(store_chunks, "create_embeddings", database.embed)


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
    monkeypatch.delenv("EMBEDDING_BATCH_SIZE", raising=False)
    if size is not None:
        monkeypatch.setenv("EMBEDDING_BATCH_SIZE", size)
    monkeypatch.setenv("EMBEDDING_DIMENSIONS", "1")
    client = Mock()
    client.embeddings.create.side_effect = lambda **kwargs: embedding_response(len(kwargs["input"]))
    database = FakeDatabase()
    monkeypatch.setattr(store_chunks, "insert_table_row", database.insert)
    chunks = [make_chunk(f"Article {i}") for i in range(450)]

    store_chunks.update_document(None, URL, client, chunks[0].document_id, chunks, {})

    assert [len(call.kwargs["input"]) for call in client.embeddings.create.call_args_list] == expected
    assert list(database.chunks) == [chunk.chunk_id for chunk in chunks]


def test_later_embedding_failure_leaves_document_untouched(monkeypatch):
    monkeypatch.setenv("EMBEDDING_BATCH_SIZE", "100")
    monkeypatch.setenv("EMBEDDING_DIMENSIONS", "1")
    client = Mock()
    client.embeddings.create.side_effect = [
        embedding_response(100),
        RuntimeError("gateway unavailable"),
    ]
    insert, delete = Mock(), Mock()
    monkeypatch.setattr(store_chunks, "insert_table_row", insert)
    monkeypatch.setattr(store_chunks, "delete_table_row", delete)
    chunks = [make_chunk(f"Article {i}") for i in range(101)]
    documentId = chunks[0].document_id
    stored = {"obsolete": {"document_id": documentId, "text_hash": "old"}}

    with pytest.raises(RuntimeError, match="gateway unavailable"):
        store_chunks.update_document(None, URL, client, documentId, chunks, stored)

    insert.assert_not_called()
    delete.assert_not_called()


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
    assert report["chunks_removed"] == 1


def test_deleted_or_superseded_documents_lose_all_their_chunks(monkeypatch):
    database = FakeDatabase(
        documents={"DELETED_EN": "deleted", "OLD_EN": "superseded", "KEPT_EN": "active"},
        chunks=[make_chunk("Article 1", "DELETED_EN"), make_chunk("Article 1", "OLD_EN"), make_chunk("Article 1", "KEPT_EN")],
    )
    use_fakes(monkeypatch, database)

    report = run([make_chunk("Article 1", "KEPT_EN")])

    assert set(database.chunks) == {"KEPT_EN#Article 1"}
    assert report["documents_removed"] == 2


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
