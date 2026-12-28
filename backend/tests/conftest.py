"""Shared fixtures. Tests never write to the team's Supabase project."""
from dataclasses import replace
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pypdf import PdfWriter

from compliance_search.auth import user_store
from compliance_search.auth.user_store import StoredUser, UsernameTakenError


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
