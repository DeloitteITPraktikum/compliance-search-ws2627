from unittest.mock import Mock

import pytest
import requests

import compliance_search.clients.rest.general_rest_api as restApi
from compliance_search.clients.rest import database_api
from compliance_search.clients.rest.general_rest_api import (
    RestApiConfigError,
    RestApiConnectionError,
    RestApiHTTPError,
    RestApiRateLimitError,
    RestApiServerError,
    RestApiTimeoutError,
    send_api_request,
    start_session,
)


def _response(statusCode: int) -> requests.Response:
    response = requests.Response()
    response.status_code = statusCode
    response._content = b""
    response.request = requests.Request("GET", "https://api.example.test").prepare()
    return response


def test_send_api_request_translates_timeout():
    session = Mock()
    session.request.side_effect = requests.Timeout("request timed out")

    with pytest.raises(RestApiTimeoutError) as error:
        send_api_request(session, "GET", "https://api.example.test")

    assert isinstance(error.value, requests.Timeout)
    assert isinstance(error.value.__cause__, requests.Timeout)


def test_send_api_request_translates_connection_error():
    session = Mock()
    session.request.side_effect = requests.ConnectionError("connection refused")

    with pytest.raises(RestApiConnectionError) as error:
        send_api_request(session, "GET", "https://api.example.test")

    assert isinstance(error.value, requests.ConnectionError)
    assert isinstance(error.value.__cause__, requests.ConnectionError)


@pytest.mark.parametrize(
    ("statusCode", "errorType"),
    [
        (401, RestApiConfigError),
        (403, RestApiConfigError),
        (404, RestApiHTTPError),
        (500, RestApiServerError),
    ],
)
def test_send_api_request_translates_http_errors(statusCode, errorType):
    session = Mock()
    session.request.return_value = _response(statusCode)

    with pytest.raises(errorType) as error:
        send_api_request(session, "GET", "https://api.example.test")

    assert isinstance(error.value, requests.HTTPError)
    assert error.value.response.status_code == statusCode


def test_send_api_request_translates_rate_limit_after_retries(monkeypatch):
    monkeypatch.setattr("compliance_search.clients.rest.general_rest_api.time.sleep", Mock())
    session = Mock()
    session.request.return_value = _response(429)

    with pytest.raises(RestApiRateLimitError) as error:
        send_api_request(session, "GET", "https://api.example.test")

    assert isinstance(error.value, requests.HTTPError)
    assert error.value.response.status_code == 429
    assert session.request.call_count == 5


def test_start_session_sets_bearer_auth_and_preserves_additional_headers():
    session = start_session("test-key", headers={"apikey": "test-key"})

    assert session.headers["Authorization"] == "Bearer test-key"
    assert session.headers["apikey"] == "test-key"


def test_only_database_sessions_include_the_supabase_key():
    with database_api.create_database_session("database-key") as database, start_session("gateway-key") as docs:
        assert database.headers["Authorization"] == "Bearer database-key"
        assert database.headers["apikey"] == "database-key"
        assert docs.headers["Authorization"] == "Bearer gateway-key"
        assert "apikey" not in docs.headers


def test_database_session_requires_a_key():
    with pytest.raises(RuntimeError, match="API key is missing"):
        database_api.create_database_session("")


def test_insert_table_rows_sends_a_bulk_upsert(monkeypatch):
    send = Mock()
    send.return_value.content = b'[{"id": 1}, {"id": 2}]'
    send.return_value.json.return_value = [{"id": 1}, {"id": 2}]
    monkeypatch.setattr(database_api, "send_api_request", send)
    rows = [{"id": 1, "value": "a"}, {"id": 2, "value": "b"}]

    result = database_api.insert_table_rows(
        None, "https://example.test", "items", rows, conflict_column="id"
    )

    assert result is None
    send.assert_called_once_with(
        None,
        "POST",
        "https://example.test/rest/v1/items",
        params={"on_conflict": "id"},
        jsonData=rows,
        headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
        timeout=30,
    )
    send.return_value.json.assert_not_called()


def test_insert_table_rows_splits_large_batches(monkeypatch):
    send = Mock()
    send.return_value.content = b"[]"
    send.return_value.json.return_value = []
    monkeypatch.setattr(database_api, "send_api_request", send)
    monkeypatch.setattr(database_api, "BULK_REQUEST_BATCH_SIZE", 2)

    database_api.insert_table_rows(
        None, "https://example.test", "items", [{"id": 1}, {"id": 2}, {"id": 3}]
    )

    assert send.call_count == 2
    assert [call.kwargs["jsonData"] for call in send.call_args_list] == [
        [{"id": 1}, {"id": 2}],
        [{"id": 3}],
    ]


def test_delete_table_rows_uses_a_quoted_in_filter(monkeypatch):
    send = Mock()
    send.return_value.content = b"[]"
    send.return_value.json.return_value = []
    monkeypatch.setattr(database_api, "send_api_request", send)
    values = ["A#1", "B,2", 'C"3', r"D\4"]

    database_api.delete_table_rows(
        None, "https://example.test", "items", "id", values
    )

    send.assert_called_once_with(
        None,
        "DELETE",
        "https://example.test/rest/v1/items",
        params={"id": 'in.("A#1","B,2","C\\"3","D\\\\4")'},
        headers={"Prefer": "return=minimal"},
        timeout=30,
    )
    send.return_value.json.assert_not_called()


def test_delete_table_rows_splits_batches_and_skips_empty_input(monkeypatch):
    send = Mock()
    send.return_value.content = b"[]"
    send.return_value.json.return_value = []
    monkeypatch.setattr(database_api, "send_api_request", send)
    monkeypatch.setattr(database_api, "BULK_REQUEST_BATCH_SIZE", 2)

    database_api.delete_table_rows(
        None, "https://example.test", "items", "id", ["a", "b", "c"]
    )
    database_api.delete_table_rows(None, "https://example.test", "items", "id", [])

    assert send.call_count == 2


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


def test_rate_limit_is_per_host(monkeypatch):
    monkeypatch.setattr(restApi, "MAX_REQUESTS_PER_MINUTE", 1)
    monkeypatch.setattr(restApi, "requestTimes", {})
    monkeypatch.setattr(restApi.time, "sleep", Mock())
    session = Mock()
    session.request.return_value = _response(200)

    send_api_request(session, "GET", "https://first.example.test")
    send_api_request(session, "GET", "https://second.example.test")

    restApi.time.sleep.assert_not_called()
    assert set(restApi.requestTimes) == {
        "first.example.test",
        "second.example.test",
    }


def test_rate_limit_wait_does_not_hold_lock(monkeypatch):
    monkeypatch.setattr(restApi, "MAX_REQUESTS_PER_MINUTE", 1)
    monkeypatch.setattr(restApi, "requestTimes", {})
    monkeypatch.setattr(restApi.time, "monotonic", Mock(side_effect=[0, 0, 60.1]))
    session = Mock()
    session.request.return_value = _response(200)

    def assert_lock_released(_wait_seconds):
        assert not restApi.requestLock.locked()

    monkeypatch.setattr(restApi.time, "sleep", assert_lock_released)

    send_api_request(session, "GET", "https://api.example.test")
    send_api_request(session, "GET", "https://api.example.test")

    assert session.request.call_count == 2
