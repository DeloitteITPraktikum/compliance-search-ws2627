"""A citation must lead to the publisher notice and unchanged original PDF, both from Supabase."""
from unittest.mock import Mock

import pytest
import requests
from fastapi.testclient import TestClient

from compliance_search import backend_config
from compliance_search.api.app import app

DOCUMENT = "/documents/32022R2554_DE"
METADATA = {
    "id": "32022R2554_DE", "version_date": "2022-12-14", "title": "DORA",
    "attribution": "Source: © EU.", "binding_note": "Only the original is authentic.",
}
TABLE_URL = "https://database.test/rest/v1/documents"
PDF_URL = "https://database.test/storage/v1/object/documents/32022R2554_DE.pdf"


@pytest.fixture
def supabase(monkeypatch):
    """Simulate the documents row and the stored PDF. Any other URL fails the test."""
    monkeypatch.setattr(backend_config, "DEFAULT_DATABASE_API_URL", "https://database.test")
    monkeypatch.setenv("SUPABASE_API_KEY", "backend-only")
    monkeypatch.delenv("GATEWAY_KEY", raising=False)
    row = Mock(status_code=200)
    row.json.return_value = [dict(METADATA, status="active")]
    pdf = Mock(status_code=200, content=b"%PDF-1.7\n\x80\xff")
    responses = {TABLE_URL: row, PDF_URL: pdf}

    def serve(session, method, url, **kwargs):
        assert method == "GET"
        assert session.headers["apikey"] == "backend-only"
        if url == TABLE_URL:
            assert kwargs["params"]["id"] == "eq.32022R2554_DE"
        return responses[url]

    monkeypatch.setattr(requests.Session, "request", serve)
    return Mock(row=row, pdf=pdf)


@pytest.fixture
def client(auth_headers):
    return TestClient(app, headers=auth_headers)


@pytest.mark.parametrize("suffix", ["", "/file"])
@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer not-a-real-token"}])
def test_documents_need_a_login(supabase, auth_headers, headers, suffix):
    response = TestClient(app, headers=headers).get(DOCUMENT + suffix)

    assert response.status_code == 401
    assert response.json() == {"detail": "Not authenticated."}


def test_source_exposes_original_notice_and_version(client, supabase):
    response = client.get(DOCUMENT)

    assert response.status_code == 200
    assert response.json() == METADATA


def test_pdf_passes_through_unchanged(client, supabase):
    response = client.get(DOCUMENT + "/file")

    assert response.headers["content-type"] == "application/pdf"
    assert response.content == supabase.pdf.content


def test_non_pdf_content_is_not_served_as_a_document(client, supabase):
    supabase.pdf.content = b"error page"

    response = client.get(DOCUMENT + "/file")

    assert response.status_code == 502


@pytest.mark.parametrize("suffix", ["", "/file"])
@pytest.mark.parametrize(("rows", "expected"), [([], 404), ([dict(METADATA, status="deleted")], 410)])
def test_unknown_and_deleted_documents(client, supabase, rows, expected, suffix):
    supabase.row.json.return_value = rows

    response = client.get(DOCUMENT + suffix)

    assert response.status_code == expected


@pytest.mark.parametrize("status", [400, 403, 404])
def test_storage_failure_hides_details(client, supabase, status):
    supabase.pdf.status_code = status
    supabase.pdf.raise_for_status.side_effect = requests.HTTPError("private details")

    response = client.get(DOCUMENT + "/file")

    assert response.status_code == 502
    assert "private details" not in response.text


def test_missing_key_is_reported_as_not_configured(client, supabase, monkeypatch):
    monkeypatch.delenv("SUPABASE_API_KEY")

    response = client.get(DOCUMENT)

    assert response.status_code == 503


@pytest.mark.parametrize("suffix", ["", "/file"])
def test_invalid_document_id_never_reaches_supabase(client, supabase, suffix):
    response = client.get("/documents/invalid%3Fid" + suffix)

    assert response.status_code == 422
