"""Shared fixtures. Tests never write to the team's Supabase project."""
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import requests

from compliance_search import backend_config
from compliance_search.auth import user_store
from compliance_search.auth.user_store import StoredUser, UsernameTakenError
from compliance_search.models import Chunk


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
