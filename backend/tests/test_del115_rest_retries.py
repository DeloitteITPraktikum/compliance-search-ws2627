from unittest.mock import Mock

import pytest
import requests

from compliance_search.clients.rest import general_rest_api as rest


@pytest.fixture(autouse=True)
def isolate_requests(monkeypatch):
    monkeypatch.setattr(rest, "requestTimes", {})
    monkeypatch.setattr(rest.time, "sleep", Mock())


@pytest.mark.parametrize("error", [requests.ConnectionError, requests.Timeout])
def test_read_retries_transient_error(error):
    session = Mock()
    response = Mock(status_code=200)
    session.request.side_effect = [error("temporary"), response]
    assert rest.send_api_request(session, "GET", "https://example.invalid") is response
    assert session.request.call_count == 2


def test_read_stops_after_five_attempts():
    session = Mock()
    session.request.side_effect = requests.ConnectionError("offline")
    with pytest.raises(rest.RestApiConnectionError):
        rest.send_api_request(session, "GET", "https://example.invalid")
    assert session.request.call_count == 5


def test_write_is_not_retried_on_connection_error():
    session = Mock()
    session.request.side_effect = requests.ConnectionError("offline")
    with pytest.raises(rest.RestApiConnectionError):
        rest.send_api_request(session, "POST", "https://example.invalid")
    assert session.request.call_count == 1
