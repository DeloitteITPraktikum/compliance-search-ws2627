"""Tests for general_rest_api: error translation, retries, rate limit and sessions for all REST calls."""

from unittest.mock import Mock

import pytest
import requests

from compliance_search.clients.rest import general_rest_api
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


def make_response(status_code: int) -> requests.Response:
    response = requests.Response()
    response.status_code = status_code
    response._content = b""
    response.request = requests.Request("GET", "https://api.example.test").prepare()
    return response

@pytest.fixture(autouse=True)
def isolate_requests(monkeypatch):
    """Reset the rate limit for each test and skip real waiting between retries."""
    monkeypatch.setattr(general_rest_api, "requestTimes", {})
    monkeypatch.setattr(general_rest_api.time, "sleep", Mock())


def test_send_api_request_returns_the_response_on_success():
    session = Mock()
    response = make_response(200)
    session.request.return_value = response

    result = send_api_request(session, "GET", "https://api.example.test")

    assert result is response
    assert session.request.call_count == 1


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
    ("status_code", "error_type"),
    [
        (401, RestApiConfigError),
        (403, RestApiConfigError),
        (404, RestApiHTTPError),
        (500, RestApiServerError),
    ],
)
def test_send_api_request_translates_http_errors(status_code, error_type):
    session = Mock()
    session.request.return_value = make_response(status_code)

    with pytest.raises(error_type) as error:
        send_api_request(session, "GET", "https://api.example.test")

    assert isinstance(error.value, requests.HTTPError)
    assert error.value.response.status_code == status_code


def test_send_api_request_translates_rate_limit_after_retries():
    session = Mock()
    session.request.return_value = make_response(429)

    with pytest.raises(RestApiRateLimitError) as error:
        send_api_request(session, "GET", "https://api.example.test")

    assert isinstance(error.value, requests.HTTPError)
    assert error.value.response.status_code == 429
    assert session.request.call_count == 5


def test_start_session_sets_bearer_auth_and_preserves_additional_headers():
    session = start_session("test-key", headers={"apikey": "test-key"})

    assert session.headers["Authorization"] == "Bearer test-key"
    assert session.headers["apikey"] == "test-key"


def test_rate_limit_is_per_host(monkeypatch):
    monkeypatch.setattr(general_rest_api, "MAX_REQUESTS_PER_MINUTE", 1)
    session = Mock()
    session.request.return_value = make_response(200)

    send_api_request(session, "GET", "https://first.example.test")
    send_api_request(session, "GET", "https://second.example.test")

    general_rest_api.time.sleep.assert_not_called()
    assert set(general_rest_api.requestTimes) == {
        "first.example.test",
        "second.example.test",
    }


def test_rate_limit_wait_does_not_hold_lock(monkeypatch):
    monkeypatch.setattr(general_rest_api, "MAX_REQUESTS_PER_MINUTE", 1)
    monkeypatch.setattr(general_rest_api.time, "monotonic", Mock(side_effect=[0, 0, 60.1]))
    session = Mock()
    session.request.return_value = make_response(200)

    def assert_lock_released(_wait_seconds):
        assert not general_rest_api.requestLock.locked()

    monkeypatch.setattr(general_rest_api.time, "sleep", assert_lock_released)

    send_api_request(session, "GET", "https://api.example.test")
    send_api_request(session, "GET", "https://api.example.test")

    assert session.request.call_count == 2



@pytest.mark.parametrize("error", [requests.ConnectionError, requests.Timeout])
def test_read_retries_transient_error(error):
    session = Mock()
    response = Mock(status_code=200)
    session.request.side_effect = [error("temporary"), response]

    result = send_api_request(session, "GET", "https://example.invalid")

    assert result is response
    assert session.request.call_count == 2


def test_read_stops_after_five_attempts():
    session = Mock()
    session.request.side_effect = requests.ConnectionError("offline")

    with pytest.raises(RestApiConnectionError):
        send_api_request(session, "GET", "https://example.invalid")

    assert session.request.call_count == 5


def test_write_is_not_retried_on_connection_error():
    session = Mock()
    session.request.side_effect = requests.ConnectionError("offline")

    with pytest.raises(RestApiConnectionError):
        send_api_request(session, "POST", "https://example.invalid")

    assert session.request.call_count == 1
