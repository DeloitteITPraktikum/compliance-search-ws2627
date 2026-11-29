import requests

from compliance_search.index import store_chunks
from compliance_search.processing.chunks import Chunk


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
    """Stands in for Supabase: remembers saved rows, no network."""

    def __init__(self, storedHashes=None, failFor=None):
        self.storedHashes = storedHashes or {}
        self.failFor = failFor
        self.saved = []

    def search(self, session, supabaseUrl, table, filters, *, columns="*", limit=None, offset=None, timeout=30):
        rows = [{"chunk_id": chunkId, "text_hash": textHash} for chunkId, textHash in self.storedHashes.items()]
        return rows[offset:offset + limit]

    def save(self, session, supabaseUrl, rows):
        if self.failFor and any(row["document_id"] == self.failFor for row in rows):
            raise requests.HTTPError("insert or update violates foreign key constraint")
        self.saved.extend(rows)


def fakeEmbeddings(client, texts):
    return [[0.1] * 1024 for _ in texts]


def useFakes(monkeypatch, database):
    monkeypatch.setattr(store_chunks, "searchTableRows", database.search)
    monkeypatch.setattr(store_chunks, "saveRows", database.save)
    monkeypatch.setattr(store_chunks, "createEmbeddings", fakeEmbeddings)


def test_read_chunks_reads_every_line_of_every_file(tmp_path):
    first, second = makeChunk("Article 1"), makeChunk("Article 2")
    (tmp_path / "32025R0301_ENChunks.jsonl").write_text(
        first.model_dump_json() + "\n" + second.model_dump_json() + "\n", encoding="utf-8"
    )

    chunks = store_chunks.readChunks(tmp_path)

    assert [chunk.chunk_id for chunk in chunks] == ["32025R0301_EN#Article 1", "32025R0301_EN#Article 2"]


def test_row_has_one_column_per_chunk_field_plus_the_embedding():
    chunk = makeChunk()

    row = store_chunks.buildRow(chunk, [0.1] * 1024)

    assert set(row) == set(Chunk.model_fields) | {"embedding_vector"}
    assert row["chunk_id"] == "32025R0301_EN#Article 5"
    assert row["document_id"] == "32025R0301_EN"
    assert row["page_start"] == 3
    assert row["text_hash"] == "hash-1"
    assert len(row["embedding_vector"]) == 1024


def test_unchanged_chunks_are_not_embedded_again(monkeypatch):
    unchanged = makeChunk("Article 1", textHash="same")
    changed = makeChunk("Article 2", textHash="new")
    new = makeChunk("Article 3", textHash="new")
    database = FakeDatabase({unchanged.chunk_id: "same", changed.chunk_id: "old"})
    useFakes(monkeypatch, database)

    toStore = store_chunks.selectChunksToStore(
        [unchanged, changed, new], store_chunks.loadStoredHashes(None, URL)
    )

    assert [chunk.chunk_id for chunk in toStore] == [changed.chunk_id, new.chunk_id]


def test_stored_hashes_are_read_page_by_page(monkeypatch):
    database = FakeDatabase({f"doc#Article {number}": "h" for number in range(2500)})
    useFakes(monkeypatch, database)

    assert len(store_chunks.loadStoredHashes(None, URL)) == 2500


def test_chunks_are_embedded_and_saved_in_batches(monkeypatch):
    database = FakeDatabase()
    useFakes(monkeypatch, database)
    chunks = [makeChunk(f"Article {number}") for number in range(250)]

    result = store_chunks.storeChunks(None, URL, None, chunks, batchSize=100)

    assert result == {"stored": 250, "failed": 0}
    assert len(database.saved) == 250


def test_a_failing_batch_is_reported_and_the_others_still_run(monkeypatch, capsys):
    database = FakeDatabase(failFor="MISSING_EN")
    useFakes(monkeypatch, database)
    chunks = [makeChunk("Article 1", documentId="MISSING_EN"), makeChunk("Article 1")]

    result = store_chunks.storeChunks(None, URL, None, chunks, batchSize=1)

    assert result == {"stored": 1, "failed": 1}
    assert "MISSING_EN" in capsys.readouterr().out


def test_rows_are_upserted_on_chunk_id_in_one_request(monkeypatch):
    calls = []
    monkeypatch.setattr(store_chunks, "sendApiRequest", lambda *args, **kwargs: calls.append((args, kwargs)))

    store_chunks.saveRows(None, URL + "/", [{"chunk_id": "a"}, {"chunk_id": "b"}])

    (args, kwargs), = calls
    assert args[1:] == ("POST", "https://example.supabase.co/rest/v1/chunks")
    assert kwargs["params"] == {"on_conflict": "chunk_id"}
    assert kwargs["jsonData"] == [{"chunk_id": "a"}, {"chunk_id": "b"}]
    assert "merge-duplicates" in kwargs["headers"]["Prefer"]
