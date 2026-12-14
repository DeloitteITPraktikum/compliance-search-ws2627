"""Tests for POST /ask: the response format from handbook/01-task.md and the error cases."""
import json
from unittest.mock import MagicMock

from compliance_search.answer import firstanswer
from compliance_search.processing.chunks import Chunk
import pytest
from fastapi.testclient import TestClient

from compliance_search.api import app as app_module
from compliance_search.api.app import app

CITATION_FIELDS = {"document_id", "version", "article", "page", "quote"}
RETRIEVED_FIELDS = {"document_id", "article"}


@pytest.fixture
def client(monkeypatch):
    chunk = Chunk(
        chunk_id="chunk_1",
        document_id="32022R2554_EN",
        family_id="32022R2554",
        version="2022-12-14",
        language="EN",
        doc_type="regulation",
        unit_type="article",
        label="Article 26",
        title=None,
        headings=[],
        page_start=46,
        page_end=46,
        text="TLPT must be performed at least every 3 years.",
        embedding_text="TLPT test",
        chunker_version="3",
        text_hash="test"
    )

    result = {
        "answer": "At least every 3 years. [1]",
        "sources": [
            {
                "passage": 1,
                "quote": "at least every 3 years"
            }
        ]
    }

    monkeypatch.setattr(
        firstanswer, "createOpenAIClient", MagicMock()
    )

    monkeypatch.setattr(
        firstanswer, "retrieve_chunks", MagicMock(return_value=[chunk])
    )

    monkeypatch.setattr(
        firstanswer, "loadLlmSettings", MagicMock()
    )

    monkeypatch.setattr(
        firstanswer, "sendPrompt",
        MagicMock(return_value=json.dumps(result))
    )

    return TestClient(app)


def test_ask_answers_in_the_handbook_format(client):
    response = client.post("/ask", json={"question": "How often must TLPT run?"})

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"answer", "citations", "retrieved"}
    assert isinstance(body["answer"], str) and body["answer"]
    assert body["citations"], "The answer must contain citations"
    for citation in body["citations"]:
        assert set(citation) == CITATION_FIELDS
    for passage in body["retrieved"]:
        assert set(passage) == RETRIEVED_FIELDS


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"question": ""},
        {"question": "   "},
        {"question": None},
        {"question": 42},
    ],
)
def test_ask_rejects_an_invalid_question(client, payload):
    response = client.post("/ask", json=payload)

    assert response.status_code == 422
    assert "detail" in response.json()


def test_ask_rejects_a_body_that_is_not_json(client):
    response = client.post("/ask", content="not json", headers={"content-type": "application/json"})

    assert response.status_code == 422
    assert "detail" in response.json()


def test_ask_turns_an_internal_error_into_a_500_response(monkeypatch):
    def broken(question):
        raise RuntimeError("search is down")

    monkeypatch.setattr(app_module, "answer_question", broken)
    client = TestClient(app, raise_server_exceptions=False)

    response = client.post("/ask", json={"question": "How often must TLPT run?"})

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    
@pytest.mark.parametrize(
    "question",
    [
        "Wie oft muss TLPT durchgeführt werden?",
        "How often must TLPT be performed?",
    ],
)
def test_ask_accepts_german_and_english(client, question):
    response = client.post("/ask", json={"question": question})

    assert response.status_code == 200
    assert isinstance(response.json()["answer"], str)
@pytest.mark.parametrize(
    "answer, passage, quote",
    [
        ("Every 3 years. [1]", 1, "Wrong quote"),
        ("Every 3 years. [99]", 99, "at least every 3 years"),
        ("Every 3 years. [2]", 1, "at least every 3 years"),
    ],
)
def test_ask_invalid_sources(client, monkeypatch, answer, passage, quote):
    result = {
        "answer": answer,
        "sources": [{"passage": passage, "quote": quote}]
    }

    fake = MagicMock(return_value=json.dumps(result))
    monkeypatch.setattr(firstanswer, "sendPrompt", fake)

    testClient = TestClient(app, raise_server_exceptions=False)
    response = testClient.post(
        "/ask", json={"question": "How often must TLPT run?"}
    )

    assert response.status_code == 500
@pytest.mark.parametrize(
    "question, answer",
    [
        ("What is the answer?", firstanswer.REFUSAL_EN),
        ("Wie lautet die Antwort?", firstanswer.REFUSAL_DE),
    ],
)
def test_ask_without_chunks(client, monkeypatch, question, answer):
    fakeChunks = MagicMock(return_value=[])
    monkeypatch.setattr(firstanswer, "retrieve_chunks", fakeChunks)

    result = {"answer": answer, "sources": []}

    fake = MagicMock(return_value=json.dumps(result))
    monkeypatch.setattr(firstanswer, "sendPrompt", fake)

    response = client.post("/ask", json={"question": question})
    body = response.json()

    assert response.status_code == 200
    assert body["answer"] == answer
    assert body["citations"] == []
    assert body["retrieved"] == []