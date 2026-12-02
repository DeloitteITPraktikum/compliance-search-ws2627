from unittest.mock import Mock

import pytest
import requests

from compliance_search.clients.general_REST_api import (
    RestApiConfigError,
    RestApiConnectionError,
    RestApiHTTPError,
    RestApiRateLimitError,
    RestApiServerError,
    RestApiTimeoutError,
    sendApiRequest,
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
        sendApiRequest(session, "GET", "https://api.example.test")

    assert isinstance(error.value, requests.Timeout)
    assert isinstance(error.value.__cause__, requests.Timeout)


def test_send_api_request_translates_connection_error():
    session = Mock()
    session.request.side_effect = requests.ConnectionError("connection refused")

    with pytest.raises(RestApiConnectionError) as error:
        sendApiRequest(session, "GET", "https://api.example.test")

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
        sendApiRequest(session, "GET", "https://api.example.test")

    assert isinstance(error.value, requests.HTTPError)
    assert error.value.response.status_code == statusCode


def test_send_api_request_translates_rate_limit_after_retries(monkeypatch):
    monkeypatch.setattr("compliance_search.clients.general_REST_api.time.sleep", Mock())
    session = Mock()
    session.request.return_value = _response(429)

    with pytest.raises(RestApiRateLimitError) as error:
        sendApiRequest(session, "GET", "https://api.example.test")

    assert isinstance(error.value, requests.HTTPError)
    assert error.value.response.status_code == 429
    assert session.request.call_count == 5
