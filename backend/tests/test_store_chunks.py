import hashlib
from unittest.mock import Mock

import pytest
import requests

from compliance_search.ingestion.indexing import store_chunks
from compliance_search.ingestion.sync import update_chunks as sync
from compliance_search.models import Chunk

URL = "https://example.supabase.co"


def makeChunk(label="Article 5", documentId="32025R0301_EN", textHash="hash-1"):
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
        if table == "documents":
            rows = [{"id": documentId, "status": status} for documentId, status in self.documents.items()]
        else:
            rows = [
                chunk.model_dump(include=set(columns.split(",")))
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

    def embed(self, client, texts):
        self.embedded += len(texts)
        return [[0.1] * 1024 for _ in texts]


def useFakes(monkeypatch, database):
    monkeypatch.setattr(store_chunks, "searchTableRows", database.search)
    monkeypatch.setattr(store_chunks, "insertTableRow", database.insert)
    monkeypatch.setattr(store_chunks, "deleteTableRow", database.delete)
    monkeypatch.setattr(store_chunks, "updateTableFields", database.patch)
    monkeypatch.setattr(store_chunks, "createEmbeddings", database.embed)


def run(chunks):
    return store_chunks.updateAllChunks(None, URL, None, chunks)


def test_read_chunks_reads_every_line_of_every_file(tmp_path):
    first, second = makeChunk("Article 1"), makeChunk("Article 2")
    (tmp_path / "32025R0301_ENChunks.jsonl").write_text(
        first.model_dump_json() + "\n" + second.model_dump_json() + "\n", encoding="utf-8"
    )

    chunks = store_chunks.readChunks(tmp_path)

    assert [chunk.chunk_id for chunk in chunks] == ["32025R0301_EN#Article 1", "32025R0301_EN#Article 2"]


def test_row_has_one_column_per_chunk_field_plus_the_embedding():
    row = store_chunks.buildRow(makeChunk(), [0.1] * 1024)

    assert set(row) == set(Chunk.model_fields) | {"embedding_vector"}
    assert row["chunk_id"] == "32025R0301_EN#Article 5"
    assert len(row["embedding_vector"]) == 1024


def test_new_document_stores_all_its_chunks(monkeypatch):
    database = FakeDatabase(documents={"32025R0301_EN": "active"})
    useFakes(monkeypatch, database)

    report = run([makeChunk("Article 1"), makeChunk("Article 2")])

    assert set(database.chunks) == {"32025R0301_EN#Article 1", "32025R0301_EN#Article 2"}
    assert report["documents_updated"] == 1
    assert report["chunks_stored"] == 2


def test_unchanged_document_is_not_embedded_again(monkeypatch):
    chunk = makeChunk("Article 1")
    database = FakeDatabase(documents={"32025R0301_EN": "active"}, chunks=[chunk])
    useFakes(monkeypatch, database)

    report = run([chunk])

    assert database.embedded == 0
    assert report["documents_unchanged"] == 1


def test_changed_document_updates_changed_chunks_and_removes_old_ones(monkeypatch):
    kept = makeChunk("Article 1", textHash="same")
    changedOld = makeChunk("Article 2", textHash="old")
    removed = makeChunk("Article 3")
    database = FakeDatabase(documents={"32025R0301_EN": "active"}, chunks=[kept, changedOld, removed])
    useFakes(monkeypatch, database)
    changedNew = makeChunk("Article 2", textHash="new")

    report = run([kept, changedNew])

    assert set(database.chunks) == {kept.chunk_id, changedNew.chunk_id}
    assert database.chunks[changedNew.chunk_id].text_hash == "new"
    assert database.embedded == 1
    assert report["chunks_removed"] == 1


def test_deleted_or_superseded_documents_lose_all_their_chunks(monkeypatch):
    database = FakeDatabase(
        documents={"DELETED_EN": "deleted", "OLD_EN": "superseded", "KEPT_EN": "active"},
        chunks=[makeChunk("Article 1", "DELETED_EN"), makeChunk("Article 1", "OLD_EN"), makeChunk("Article 1", "KEPT_EN")],
    )
    useFakes(monkeypatch, database)

    report = run([makeChunk("Article 1", "KEPT_EN")])

    assert set(database.chunks) == {"KEPT_EN#Article 1"}
    assert report["documents_removed"] == 2


def test_chunks_of_inactive_documents_are_not_stored(monkeypatch):
    database = FakeDatabase(documents={"DELETED_EN": "deleted"})
    useFakes(monkeypatch, database)

    run([makeChunk("Article 1", "DELETED_EN")])

    assert database.chunks == {}


def test_a_failing_document_keeps_its_old_chunks_and_the_others_continue(monkeypatch, capsys):
    oldChunk = makeChunk("Article 9", "BROKEN_EN")
    database = FakeDatabase(
        documents={"BROKEN_EN": "active", "GOOD_EN": "active"},
        chunks=[oldChunk],
        failFor="BROKEN_EN",
    )
    useFakes(monkeypatch, database)

    report = run([makeChunk("Article 1", "BROKEN_EN"), makeChunk("Article 1", "GOOD_EN")])

    assert oldChunk.chunk_id in database.chunks  # old version kept, not half deleted
    assert "GOOD_EN#Article 1" in database.chunks
    assert report["documents_failed"] == 1
    assert "BROKEN_EN" in capsys.readouterr().out


def test_stored_rows_are_read_page_by_page(monkeypatch):
    database = FakeDatabase(documents={f"DOC{number}_EN": "active" for number in range(2500)})
    useFakes(monkeypatch, database)

    assert len(store_chunks.loadDocumentStatuses(None, URL)) == 2500


def test_changed_chunker_version_updates_unchanged_text(monkeypatch):
    old = makeChunk()
    new = old.model_copy(update={"chunker_version": "3"})

    database = FakeDatabase(
        documents={old.document_id: "active"},
        chunks=[old],
    )
    useFakes(monkeypatch, database)

    report = run([new])

    assert report["documents_updated"] == 1
    assert database.chunks[old.chunk_id].chunker_version == "3"


def test_inactive_chunks_removed_without_new_chunks(monkeypatch):
    database = FakeDatabase(
        documents={
            "DELETED_EN": "deleted",
            "OLD_EN": "superseded",
            "REPEALED_EN": "repealed",
        },
        chunks=[
            makeChunk(documentId="DELETED_EN"),
            makeChunk(documentId="OLD_EN"),
            makeChunk(documentId="REPEALED_EN"),
        ],
    )
    useFakes(monkeypatch, database)

    report = run([])

    assert database.chunks == {}
    assert report["documents_removed"] == 3


def syncFakes(monkeypatch, database, metadata, chunks):
    """Run the actual nightly loop and chunk writes with an in-memory database."""
    useFakes(monkeypatch, database)
    monkeypatch.setattr(sync, "startSession", Mock())
    monkeypatch.setattr(sync, "createOpenAIClient", Mock())
    monkeypatch.setattr(sync, "loadActiveDocuments", Mock(return_value=[metadata]))
    monkeypatch.setattr(sync, "downloadPdf", Mock(return_value=b"pdf"))
    monkeypatch.setattr(sync, "create_converter", Mock())
    monkeypatch.setattr(sync, "parseDocument", Mock())
    monkeypatch.setattr(sync, "chunkDocument", Mock(return_value=chunks))
    monkeypatch.setattr(sync, "updateTableFields", Mock(return_value=[{"id": metadata["id"]}]))


@pytest.mark.parametrize("failure", ["short_embedding", "missing_patch_target", "failed_insert"])
def test_failed_writes_do_not_mark_document(monkeypatch, failure):
    chunk = makeChunk()
    database = FakeDatabase(documents={chunk.document_id: "active"})
    metadata = {"id": chunk.document_id, "doc_type": chunk.doc_type}
    syncFakes(monkeypatch, database, metadata, [chunk])
    if failure == "short_embedding":
        monkeypatch.setattr(store_chunks, "createEmbeddings", lambda client, texts: [])
    elif failure == "missing_patch_target":
        database.chunks[chunk.chunk_id] = chunk.model_copy(update={"page_start": 2})
        monkeypatch.setattr(store_chunks, "updateTableFields", Mock(return_value=[]))
    else:
        database.failFor = chunk.document_id

    with pytest.raises(RuntimeError, match="Document or chunk update failed"):
        sync.updateChunks(URL, "fake-key")

    sync.updateTableFields.assert_not_called()
    assert chunk not in database.chunks.values()


def test_sync_repairs_citations_and_missing_chunks_then_skips(monkeypatch):
    first, second = makeChunk("Article 1"), makeChunk("Article 2")
    database = FakeDatabase(documents={first.document_id: "active"})
    metadata = {"id": first.document_id, "doc_type": first.doc_type, "version_date": first.version}
    syncFakes(monkeypatch, database, metadata, [first, second])
    load = Mock(wraps=store_chunks.loadStoredChunks)
    monkeypatch.setattr(sync, "loadStoredChunks", load)

    def save(session, url, table, column, value, fields, *, columns):
        assert fields == {"indexed_fingerprint": sync.documentFingerprint(metadata), "indexed_chunk_count": 2}
        metadata.update(fields)
        return [{"id": value}]

    monkeypatch.setattr(sync, "updateTableFields", save)

    def refresh(pdf):
        sync.downloadPdf.return_value = pdf
        metadata["sha256"] = hashlib.sha256(pdf).hexdigest()
        load.reset_mock()
        report = sync.updateChunks(URL, "fake-key")
        load.assert_called_once()
        return report

    assert refresh(b"original")["documents_indexed"] == 1
    assert database.embedded == 2

    metadata["version_date"] = "2026-01-01"
    sync.chunkDocument.return_value = [
        c.model_copy(update={"version": metadata["version_date"], "page_start": 4, "page_end": 5})
        for c in (first, second)
    ]
    assert refresh(b"moved")["chunks"]["chunks_stored"] == 2
    assert list(database.chunks.values()) == sync.chunkDocument.return_value
    assert database.embedded == 2

    del database.chunks[second.chunk_id]
    assert refresh(b"moved")["chunks"]["chunks_stored"] == 1
    assert list(database.chunks.values()) == sync.chunkDocument.return_value
    assert database.embedded == 3

    inactive = makeChunk(documentId="OLD_EN")
    database.documents[inactive.document_id] = "deleted"
    database.chunks[inactive.chunk_id] = inactive
    sync.downloadPdf.reset_mock()
    report = refresh(b"moved")
    assert report["documents_skipped"] == 1
    assert report["chunks"]["documents_removed"] == 1
    assert inactive.chunk_id not in database.chunks
    sync.downloadPdf.assert_not_called()
