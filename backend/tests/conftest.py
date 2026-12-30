"""Shared fixtures. Tests never write to the team's Supabase project."""
from dataclasses import replace
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import requests
from pypdf import PdfWriter

from compliance_search import backend_config
from compliance_search.auth import user_store
from compliance_search.auth.user_store import StoredUser, UsernameTakenError
from compliance_search.models import Chunk


@pytest.fixture
def auth_settings(monkeypatch):
    """Use a test-only signing key and ignore any local admin credentials"""
    jwt_secret = "test-secret-with-at-least-32-bytes!"
    monkeypatch.setenv("JWT_SECRET", jwt_secret)
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", "5")
    monkeypatch.delenv("ADMIN_USERNAME", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    return jwt_secret


@pytest.fixture
def fake_users_api(monkeypatch):
    """Keep the real user adapter and replace its rest calls for adapter and outage tests"""
    from unittest.mock import Mock
    method_names = ("search_table_rows", "insert_table_row", "update_table_fields", "delete_table_row")
    mock_api = Mock(spec=method_names)
    monkeypatch.setattr(user_store, "_connection", lambda: (None, "https://db.invalid"))
    for name in method_names:
        operation = getattr(mock_api, name)
        operation.return_value = []
        monkeypatch.setattr(user_store, name, operation)
    return mock_api


@pytest.fixture
def fake_user_store(monkeypatch):
    """Replace the users table with a dict keyed by username, and return the dict."""
    users: dict[str, StoredUser] = {}

    def create_user(user):
        if user.username in users:
            raise UsernameTakenError(user.username)
        users[user.username] = user

    def update_user(username, fields):
        if username not in users:
            return None
        users[username] = replace(users[username], **fields)
        return users[username]

    def delete_user(username):
        return users.pop(username, None) is not None

    monkeypatch.setattr(user_store, "get_user", lambda username: users.get(username))
    monkeypatch.setattr(user_store, "list_users", lambda: list(users.values()))
    monkeypatch.setattr(user_store, "create_user", create_user)
    monkeypatch.setattr(user_store, "update_user", update_user)
    monkeypatch.setattr(user_store, "delete_user", delete_user)
    return users


class FakeDatabase:
    """In-memory database client, with the same return shapes as the REST helpers.

    Documents return rows like {"id": "DOC_EN", "status": "active"}. Chunk
    reads project the requested columns. Upserts record the full payload
    including embedding_vector, and a citation patch returns [{"chunk_id": id}].
    """

    def __init__(self, documents=None, chunks=None, fail_for=None):
        self.documents = documents or {}  # id -> status
        self.chunks = {chunk.chunk_id: chunk for chunk in (chunks or [])}  # chunk_id -> Chunk
        self.fail_for = fail_for
        self.saved_batches = []
        self.deleted_batches = []

    def search(self, session, supabaseUrl, table, filters, *, columns="*", limit=None, offset=None, timeout=30):
        if table == "documents":
            assert filters == {"order": "id.asc"}
            assert columns == "id,status"
            rows = [{"id": document_id, "status": status} for document_id, status in self.documents.items()]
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
            if row["document_id"] == self.fail_for:
                raise requests.HTTPError("insert or update violates foreign key constraint")
            fields = {key: value for key, value in row.items() if key != "embedding_vector"}
            self.chunks[row["chunk_id"]] = Chunk(**fields)

    def patch(self, session, url, table, column, value, fields, *, columns):
        assert (table, column, columns) == ("chunks", "chunk_id", "chunk_id")
        assert "embedding_vector" not in fields
        if value not in self.chunks:
            return []
        self.chunks[value] = self.chunks[value].model_copy(update=fields)
        return [{"chunk_id": value}]

    def delete_many(self, session, supabase_url, table, column, values, *, timeout=30):
        assert table == "chunks"
        self.deleted_batches.append((column, list(values)))
        values = set(values)
        self.chunks = {
            chunk_id: chunk for chunk_id, chunk in self.chunks.items()
            if getattr(chunk, column) not in values
        }


@pytest.fixture
def fake_chunk_database(monkeypatch):
    """Seed a private database per test and replace calls where they are used."""
    from compliance_search.clients.rest import database_api
    from compliance_search.ingestion.indexing import store_chunks

    def create(documents=None, chunks=None, fail_for=None):
        database = FakeDatabase(documents, chunks, fail_for)
        monkeypatch.setattr(database_api, "search_table_rows", database.search)
        monkeypatch.setattr(store_chunks, "insert_table_rows", database.save)
        monkeypatch.setattr(store_chunks, "delete_table_rows", database.delete_many)
        monkeypatch.setattr(store_chunks, "update_table_fields", database.patch)
        return database

    return create


@pytest.fixture
def embedding_response():
    """Return SDK-shaped data, e.g. data[0].index = 0, data[0].embedding = [1.0].

    One dimension keeps test data small. Reverse the response order so that
    matching vectors to texts depends on the SDK index, not list position.
    """
    def response(count):
        return SimpleNamespace(data=[
            SimpleNamespace(index=i, embedding=[float(i + 1)])
            for i in reversed(range(count))
        ])

    return response


@pytest.fixture
def fake_embedding_client(monkeypatch, embedding_response):
    """Run the real batching and ordering code against an offline SDK client."""
    monkeypatch.setattr(backend_config, "DEFAULT_EMBEDDING_DIMENSIONS", 1)
    client = Mock()
    client.embeddings.create.side_effect = lambda *, model, input: embedding_response(len(input))
    return client


@pytest.fixture
def blank_pdf():
    """The bytes of a valid PDF with one empty page."""
    pdf = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(200, 200)
    writer.write(pdf)
    return pdf.getvalue()


@pytest.fixture
def fake_docling(monkeypatch):
    """Replace Docling's conversion. Set return_value.document to what Docling should read."""
    from docling.datamodel.base_models import ConversionStatus
    from docling.document_converter import DocumentConverter

    fake = Mock(return_value=Mock(status=ConversionStatus.SUCCESS, errors=[]))
    monkeypatch.setattr(DocumentConverter, "convert", fake)
    return fake


@pytest.fixture
def fake_page_words(monkeypatch):
    """Replace the words pypdf reads from a page with the returned dict {page number: words}."""
    from compliance_search.ingestion.parsing import headings

    words = {}
    monkeypatch.setattr(headings, "PdfReader", lambda path: None)
    monkeypatch.setattr(headings, "layout_words", lambda reader, page: words[page])
    return words


@pytest.fixture
def document_row():
    """A row of the documents table (db/migrations), with the example values of openapi/document-api.json."""
    return {
        "id": "32025R0301_EN", "family_id": "32025R0301", "language": "EN",
        "title": "Delegated Regulation (EU) 2025/301", "doc_type": "delegated_regulation",
        "version_date": "2024-10-23", "status": "active", "updated_at": "2026-10-20T08:00:00Z",
        "sha256": "47a209a9f73e228e85e1dad2934d917d5791629fc98add06fc6fda0acb872dbf",
        "pages": 5, "size_bytes": 521410,
        "source_url": "http://publications.europa.eu/resource/celex/32025R0301",
        "attribution": "Source: EUR-Lex", "binding_note": "Courtesy copy", "supersedes": "[]", "superseded_by": "[]",
        "corrects": "[]", "corrected_by": "[]", "repealed_by": "[]", "outdated_by": "[]", "corrects_articles": "[]",
        "last_synced_at": "2026-10-20T08:00:00Z",
        "indexed_fingerprint": None, "indexed_chunk_count": None,
    }


@pytest.fixture
def fake_ingestion_services(monkeypatch):
    """Replace the database, the PDF download and the embeddings of the chunk update.

    Fill `rows` with document rows. `download`, `save` and `delete` are mocks.
    """
    from compliance_search.ingestion.indexing import store_chunks
    from compliance_search.ingestion.sync import update_chunks as update

    rows = []
    download = Mock(side_effect=lambda session, url, doc_id: doc_id.encode())
    save, delete = Mock(), Mock()
    monkeypatch.setattr(update, "create_database_session", lambda key: None)
    monkeypatch.setattr(update, "create_openai_client", lambda apiKey: None)
    monkeypatch.setattr(update, "load_active_documents", lambda *_: rows)
    monkeypatch.setattr(update, "download_pdf", download)
    for module in (update, store_chunks):
        monkeypatch.setattr(module, "load_document_statuses", lambda *_: {row["id"]: "active" for row in rows})
        monkeypatch.setattr(module, "load_stored_chunks", lambda *_: {})
    monkeypatch.setattr(store_chunks, "create_embeddings", lambda client, texts: [[0.1] for _ in texts])
    monkeypatch.setattr(store_chunks, "insert_table_rows", save)
    monkeypatch.setattr(store_chunks, "delete_table_rows", delete)
    return SimpleNamespace(rows=rows, download=download, save=save, delete=delete)
