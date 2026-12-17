"""Tests for POST /ask: citation ranges, retrieval and error handling."""
import json
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from compliance_search.api import app as app_module
from compliance_search.api.app import app
from compliance_search.query.answer import answer_pipeline
from compliance_search.query.answer.prompt_check import TLPT_CHUNK
from compliance_search.query.retrieval import vector_search
from compliance_search.query.retrieval.prompt_builder import REFUSAL_DE, REFUSAL_EN

CITATION_FIELDS = {"document_id", "version", "article", "page", "page_start", "page_end", "quote"}
RETRIEVED_FIELDS = {"document_id", "article"}


@pytest.fixture
def page_start():
    return TLPT_CHUNK.page_start


@pytest.fixture
def gateway(monkeypatch, page_start):
    """Run the actual HTTP route and pipeline with local gateway and database responses."""
    monkeypatch.setenv("GATEWAY_KEY", "test")
    monkeypatch.setenv("SUPABASE_API_KEY", "test")
    monkeypatch.setenv("SUPABASE_URL", "https://db.invalid")
    monkeypatch.setenv("EMBEDDING_DIMENSIONS", "2")
    client = MagicMock()
    monkeypatch.setattr(answer_pipeline, "create_openai_client", lambda: client)
    gateway = client.__enter__.return_value
    gateway.embeddings.create.return_value.data = [MagicMock(index=0, embedding=[0.1, 0.2])]
    row = TLPT_CHUNK.model_dump()
    row["page_start"] = page_start

    def match(session, method, url, *, jsonData, timeout):
        assert method == "POST" and url == "https://db.invalid/rest/v1/rpc/match_chunks"
        assert jsonData["query_embedding"] == [0.1, 0.2]
        response = MagicMock()
        response.json.return_value = [{"chunk_id": TLPT_CHUNK.chunk_id}]
        return response

    monkeypatch.setattr(vector_search, "send_api_request", match)
    monkeypatch.setattr(vector_search, "search_table_rows", lambda *args, **kwargs: [row])
    return gateway


@pytest.fixture
def client(gateway):
    return TestClient(app)


@pytest.mark.parametrize("page_start", [46, 45])
def test_ask_returns_the_passage_page_range(client, gateway, page_start):
    chat = gateway.chat.completions.create
    chat.return_value.choices[0].message.content = json.dumps({
        "answer": "Testing at least every three years [1].",
        "sources": [{"passage": 1, "quote": "at least every 3 years"}],
    })
    response = client.post("/ask", json={"question": "How often must TLPT run?"})

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"answer", "citations", "retrieved"}
    prompt = chat.call_args.kwargs["messages"][1]["content"]
    assert TLPT_CHUNK.text in prompt and "<question>How often must TLPT run?</question>" in prompt
    assert body["answer"] == "Testing at least every three years [1]."
    citation, = body["citations"]
    assert citation["quote"] == "at least every 3 years"
    assert citation["page"] == page_start
    assert (citation["page_start"], citation["page_end"]) == (page_start, 46)
    assert body["retrieved"] == [{"document_id": TLPT_CHUNK.document_id, "article": "Article 26"}]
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


@pytest.mark.parametrize(("question", "refusal"), [
    ("  Welche Regeln gelten für Katzen? ", REFUSAL_DE),
    ("Which rules apply to cats?", REFUSAL_EN),
])
def test_ask_embeds_the_actual_question_and_returns_refusal(client, gateway, question, refusal):
    gateway.chat.completions.create.return_value.choices[0].message.content = json.dumps(
        {"answer": refusal, "sources": []}
    )
    response = client.post("/ask", json={"question": question})
    assert response.status_code == 200
    assert gateway.embeddings.create.call_args.kwargs["input"] == [question.strip()]
    assert response.json()["answer"] == refusal
    assert response.json()["citations"] == []


@pytest.mark.parametrize("output", [
    "invalid JSON",
    json.dumps({"answer": "Every day [1].", "sources": [{"passage": 1, "quote": "every day"}]}),
])
def test_invalid_model_output_fails_without_a_second_generation(gateway, output):
    chat = gateway.chat.completions.create
    chat.return_value.choices[0].message.content = output
    client = TestClient(app, raise_server_exceptions=False)
    response = client.post("/ask", json={"question": "How often?"})
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    chat.assert_called_once()


def test_ask_requests_the_answer_json_schema(client, gateway):
    chat = gateway.chat.completions.create
    chat.return_value.choices[0].message.content = json.dumps({
        "answer": "Testing at least every three years [1].",
        "sources": [{"passage": 1, "quote": "at least every 3 years"}],
    })
    client.post("/ask", json={"question": "How often must TLPT run?"})

    response_format = chat.call_args.kwargs["response_format"]
    assert response_format["type"] == "json_schema"
    assert response_format["json_schema"]["strict"] is True
