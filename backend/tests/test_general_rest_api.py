from unittest.mock import Mock

import pytest
import requests

import compliance_search.clients.rest.general_rest_api as restApi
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

@pytest.fixture(autouse=True)
def isolate_requests(monkeypatch):
    """Reset the rate limit for each test and skip real waiting between retries."""
    monkeypatch.setattr(restApi, "requestTimes", {})
    monkeypatch.setattr(restApi.time, "sleep", Mock())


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


def test_rate_limit_is_per_host(monkeypatch):
    monkeypatch.setattr(restApi, "MAX_REQUESTS_PER_MINUTE", 1)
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
    monkeypatch.setattr(restApi.time, "monotonic", Mock(side_effect=[0, 0, 60.1]))
    session = Mock()
    session.request.return_value = _response(200)

    def assert_lock_released(_wait_seconds):
        assert not restApi.requestLock.locked()

    monkeypatch.setattr(restApi.time, "sleep", assert_lock_released)

    send_api_request(session, "GET", "https://api.example.test")
    send_api_request(session, "GET", "https://api.example.test")

    assert session.request.call_count == 2
