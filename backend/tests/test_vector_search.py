from unittest.mock import MagicMock

import pytest

from compliance_search.query.answer.prompt_check import TLPT_CHUNK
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
        "match_count": 10,
        "min_similarity": -1.0,
    }


def test_empty_response_returns_empty_list(fake_request):
    fake_request.return_value.content = b""
    assert search_similar_chunks(MagicMock(), SUPABASE_URL, [0.1]) == []


def test_empty_embedding_raises(fake_request):
    with pytest.raises(ValueError):
        search_similar_chunks(MagicMock(), SUPABASE_URL, [])
    fake_request.assert_not_called()


def test_lookup_restores_similarity_order_and_skips_missing_ids(monkeypatch):
    lookup = MagicMock(return_value=[
        dict(TLPT_CHUNK.model_dump(), chunk_id="last"),
        dict(TLPT_CHUNK.model_dump(), chunk_id="first#001"),
    ])
    monkeypatch.setattr(vector_search, "search_table_rows", lookup)
    ids = ["first#001", "missing", "last"]
    result = vector_search.load_chunks_by_ids(MagicMock(), SUPABASE_URL, ids)
    assert [c.chunk_id for c in result] == ["first#001", "last"]
    assert lookup.call_args.args[3]["chunk_id"].startswith('in.("first#001",')
    assert lookup.call_args.kwargs["columns"] == ",".join(vector_search.Chunk.model_fields)


def test_empty_lookup_skips_database(monkeypatch):
    lookup = MagicMock()
    monkeypatch.setattr(vector_search, "search_table_rows", lookup)
    assert not vector_search.load_chunks_by_ids(MagicMock(), SUPABASE_URL, [])
    lookup.assert_not_called()
