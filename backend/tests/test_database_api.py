"""Tests for database_api: database sessions, bulk upsert and delete, and input checks before a request."""
from unittest.mock import Mock

import pytest

from compliance_search.clients.rest import database_api
from compliance_search.clients.rest.general_rest_api import start_session


@pytest.fixture
def fake_send(monkeypatch):
    """Replace send_api_request so no request reaches Supabase."""
    fake = Mock()
    fake.return_value.content = b"[]"
    fake.return_value.json.return_value = []
    monkeypatch.setattr(database_api, "send_api_request", fake)
    return fake


def test_only_database_sessions_include_the_supabase_key():
    with database_api.create_database_session("database-key") as database, start_session("gateway-key") as docs:
        assert database.headers["Authorization"] == "Bearer database-key"
        assert database.headers["apikey"] == "database-key"
        assert docs.headers["Authorization"] == "Bearer gateway-key"
        assert "apikey" not in docs.headers


def test_database_session_requires_a_key():
    with pytest.raises(RuntimeError, match="API key is missing"):
        database_api.create_database_session("")


def test_insert_table_rows_sends_a_bulk_upsert(fake_send):
    rows = [{"id": 1, "value": "a"}, {"id": 2, "value": "b"}]

    result = database_api.insert_table_rows(
        None, "https://example.test", "items", rows, conflict_column="id"
    )

    assert result is None
    fake_send.assert_called_once_with(
        None,
        "POST",
        "https://example.test/rest/v1/items",
        params={"on_conflict": "id"},
        jsonData=rows,
        headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
        timeout=30,
    )
    fake_send.return_value.json.assert_not_called()


def test_insert_table_rows_splits_large_batches(fake_send, monkeypatch):
    monkeypatch.setattr(database_api, "BULK_REQUEST_BATCH_SIZE", 2)

    database_api.insert_table_rows(
        None, "https://example.test", "items", [{"id": 1}, {"id": 2}, {"id": 3}]
    )

    assert fake_send.call_count == 2
    assert [call.kwargs["jsonData"] for call in fake_send.call_args_list] == [
        [{"id": 1}, {"id": 2}],
        [{"id": 3}],
    ]


def test_delete_table_rows_uses_a_quoted_in_filter(fake_send):
    values = ["A#1", "B,2", 'C"3', r"D\4"]

    database_api.delete_table_rows(None, "https://example.test", "items", "id", values)

    fake_send.assert_called_once_with(
        None,
        "DELETE",
        "https://example.test/rest/v1/items",
        params={"id": 'in.("A#1","B,2","C\\"3","D\\\\4")'},
        headers={"Prefer": "return=minimal"},
        timeout=30,
    )
    fake_send.return_value.json.assert_not_called()


def test_delete_table_rows_splits_batches_and_skips_empty_input(fake_send, monkeypatch):
    monkeypatch.setattr(database_api, "BULK_REQUEST_BATCH_SIZE", 2)

    database_api.delete_table_rows(None, "https://example.test", "items", "id", ["a", "b", "c"])
    database_api.delete_table_rows(None, "https://example.test", "items", "id", [])

    assert [call.kwargs["params"] for call in fake_send.call_args_list] == [
        {"id": 'in.("a","b")'},
        {"id": 'in.("c")'},
    ]


@pytest.mark.parametrize("document_id", ["", "a/b", r"a\b"])
def test_pdf_paths_reject_invalid_ids_before_making_a_request(document_id):
    session = Mock()

    with pytest.raises(ValueError, match="documentId"):
        database_api.download_pdf(session, "https://example.test", document_id)

    session.request.assert_not_called()


def test_table_names_are_validated_before_making_a_request():
    session = Mock()

    with pytest.raises(ValueError, match="table is invalid"):
        database_api.search_table_rows(session, "https://example.test", "docs?select=*", {})

    session.request.assert_not_called()