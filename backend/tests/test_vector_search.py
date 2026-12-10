from unittest.mock import MagicMock

import pytest

from compliance_search.query.retrieval import vector_search
from compliance_search.query.retrieval.vector_search import searchSimilarChunks

SUPABASE_URL = "https://test.supabase.co/"


@pytest.fixture
def fakeRequest(monkeypatch):
    # ersetzt sendApiRequest, damit keine echte Anfrage an Supabase rausgeht
    fake = MagicMock()
    fake.return_value.content = b"[]"
    fake.return_value.json.return_value = []
    monkeypatch.setattr(vector_search, "sendApiRequest", fake)
    return fake


def test_returns_chunk_ids_in_order(fakeRequest):
    fakeRequest.return_value.json.return_value = [
        {"chunk_id": "doc1_3", "similarity": 0.91},
        {"chunk_id": "doc2_1", "similarity": 0.84},
    ]
    assert searchSimilarChunks(MagicMock(), SUPABASE_URL, [0.1, 0.2]) == ["doc1_3", "doc2_1"]


def test_calls_match_function_with_defaults(fakeRequest):
    session = MagicMock()
    searchSimilarChunks(session, SUPABASE_URL, [0.1, 0.2])
    args, kwargs = fakeRequest.call_args
    assert args == (session, "POST", "https://test.supabase.co/rest/v1/rpc/match_chunks")
    assert kwargs["jsonData"] == {
        "query_embedding": [0.1, 0.2],
        "match_count": 10,
        "min_similarity": -1.0,
    }


def test_empty_response_returns_empty_list(fakeRequest):
    fakeRequest.return_value.content = b""
    assert searchSimilarChunks(MagicMock(), SUPABASE_URL, [0.1]) == []


def test_empty_embedding_raises(fakeRequest):
    with pytest.raises(ValueError):
        searchSimilarChunks(MagicMock(), SUPABASE_URL, [])
    fakeRequest.assert_not_called()
