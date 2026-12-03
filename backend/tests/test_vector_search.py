from unittest.mock import MagicMock

import pytest

from compliance_search.retrieval import vector_search
from compliance_search.retrieval.vector_search import (
    VectorSearchSettings,
    loadVectorSearchSettings,
    searchSimilarChunks,
)

SUPABASE_URL = "https://test.supabase.co/"


@pytest.fixture(autouse=True)
def cleanEnv(monkeypatch):
    # damit Werte aus einer echten .env die Tests nicht beeinflussen
    monkeypatch.delenv("VECTOR_SEARCH_MATCH_COUNT", raising=False)
    monkeypatch.delenv("VECTOR_SEARCH_MIN_SIMILARITY", raising=False)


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
        "match_count": 5,
        "min_similarity": 0.7,
    }


def test_uses_values_from_env(fakeRequest, monkeypatch):
    monkeypatch.setenv("VECTOR_SEARCH_MATCH_COUNT", "8")
    monkeypatch.setenv("VECTOR_SEARCH_MIN_SIMILARITY", "0.6")
    searchSimilarChunks(MagicMock(), SUPABASE_URL, [0.1])
    payload = fakeRequest.call_args.kwargs["jsonData"]
    assert payload["match_count"] == 8 and payload["min_similarity"] == 0.6


def test_call_arguments_override_env(fakeRequest, monkeypatch):
    monkeypatch.setenv("VECTOR_SEARCH_MATCH_COUNT", "8")
    searchSimilarChunks(MagicMock(), SUPABASE_URL, [0.1], matchCount=10, minSimilarity=0.2)
    payload = fakeRequest.call_args.kwargs["jsonData"]
    assert payload["match_count"] == 10 and payload["min_similarity"] == 0.2


def test_load_settings_defaults():
    assert loadVectorSearchSettings() == VectorSearchSettings(matchCount=5, minSimilarity=0.7)


def test_empty_response_returns_empty_list(fakeRequest):
    fakeRequest.return_value.content = b""
    assert searchSimilarChunks(MagicMock(), SUPABASE_URL, [0.1]) == []


@pytest.mark.parametrize("embedding, options", [
    ([], {}),
    ([0.1], {"matchCount": 0}),
    ([0.1], {"minSimilarity": 1.5}),
])
def test_invalid_input_raises(fakeRequest, embedding, options):
    with pytest.raises(ValueError):
        searchSimilarChunks(MagicMock(), SUPABASE_URL, embedding, **options)
    fakeRequest.assert_not_called()
