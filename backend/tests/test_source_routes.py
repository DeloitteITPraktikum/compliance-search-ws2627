"""A citation must lead to the publisher notice and unchanged original PDF."""
from unittest.mock import Mock

import pytest
import requests
from fastapi.testclient import TestClient

from compliance_search import backend_config
from compliance_search.api.app import app

DOCUMENT = "/documents/32022R2554_DE"


@pytest.fixture
def upstream(monkeypatch):
    monkeypatch.setattr(backend_config, "DEFAULT_DOCUMENT_API_URL", "https://documents.test")
    monkeypatch.setenv("GATEWAY_KEY", "backend-only")
    response = Mock(status_code=200)

    def serve(session, method, url, **kwargs):
        assert method == "GET"
        assert session.headers["Authorization"] == "Bearer backend-only"
        assert url == "https://documents.test" + response.path
        return response

    monkeypatch.setattr(requests.Session, "request", serve)
    return response


def test_source_exposes_original_notice_and_version(upstream):
    upstream.path = DOCUMENT
    metadata = {
        "id": "32022R2554_DE", "version_date": "2022-12-14", "title": "DORA",
        "attribution": "Source: © EU.", "binding_note": "Only the original is authentic.",
    }
    upstream.json.return_value = dict(metadata, status="active", sha256="not needed by the UI")
    response = TestClient(app).get(DOCUMENT)
    assert response.status_code == 200
    assert response.json() == metadata


def test_pdf_passes_through_unchanged(upstream):
    upstream.path = DOCUMENT + "/file"
    upstream.content = b"%PDF-1.7\n\x80\xff"
    response = TestClient(app).get(upstream.path)
    assert response.headers["content-type"] == "application/pdf"
    assert response.content == upstream.content


def test_non_pdf_response_is_not_served_as_a_document(upstream):
    upstream.path = DOCUMENT + "/file"
    upstream.content = b"error page"
    assert TestClient(app).get(upstream.path).status_code == 502


@pytest.mark.parametrize(("status", "expected"), [(404, 404), (410, 410), (403, 502)])
def test_missing_document_and_upstream_errors(upstream, status, expected):
    upstream.path = DOCUMENT + "/file"
    upstream.status_code = status
    upstream.raise_for_status.side_effect = requests.HTTPError("private details")
    response = TestClient(app).get(upstream.path)
    assert response.status_code == expected
    assert "private details" not in response.text


@pytest.mark.parametrize("suffix", ["", "/file"])
def test_invalid_document_id_never_reaches_service(upstream, suffix):
    assert TestClient(app).get("/documents/invalid%3Fid" + suffix).status_code == 422
