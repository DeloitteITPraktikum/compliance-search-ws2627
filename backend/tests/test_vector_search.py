from unittest.mock import MagicMock

import pytest

from compliance_search.query.retrieval import vector_search
from compliance_search.query.retrieval.vector_search import search_similar_chunks

SUPABASE_URL = "https://test.supabase.co/"


@pytest.fixture
def fake_request(monkeypatch):
    # ersetzt send_api_request, damit keine echte Anfrage an Supabase rausgeht
    fake = MagicMock()
    fake.return_value.content = b"[]"
    fake.return_value.json.return_value = []
    monkeypatch.setattr(vector_search, "send_api_request", fake)
    return fake


def test_returns_chunk_ids_in_order(fake_request):
    fake_request.return_value.json.return_value = [
        {"chunk_id": "doc1_3", "similarity": 0.91},
        {"chunk_id": "doc2_1", "similarity": 0.84},
    ]
    assert search_similar_chunks(MagicMock(), SUPABASE_URL, [0.1, 0.2]) == ["doc1_3", "doc2_1"]


def test_calls_match_function_with_defaults(fake_request):
    session = MagicMock()
    search_similar_chunks(session, SUPABASE_URL, [0.1, 0.2])
    args, kwargs = fake_request.call_args
    assert args == (session, "POST", "https://test.supabase.co/rest/v1/rpc/match_chunks")
    assert kwargs["jsonData"] == {
        "query_embedding": [0.1, 0.2],
        "match_count": 5,
        "min_similarity": 0.7,
    }


def test_empty_response_returns_empty_list(fake_request):
    fake_request.return_value.content = b""
    assert search_similar_chunks(MagicMock(), SUPABASE_URL, [0.1]) == []


def test_empty_embedding_raises(fake_request):
    with pytest.raises(ValueError):
        search_similar_chunks(MagicMock(), SUPABASE_URL, [])
    fake_request.assert_not_called()
