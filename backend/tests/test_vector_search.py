from unittest.mock import MagicMock

import pytest

from compliance_search.retrieval import vector_search
from compliance_search.retrieval.vector_search import searchSimilarChunks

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
        "min_similarity": 0.7,
    }


def test_empty_response_returns_empty_list(fakeRequest):
    fakeRequest.return_value.content = b""
    assert searchSimilarChunks(MagicMock(), SUPABASE_URL, [0.1]) == []


def test_empty_embedding_raises(fakeRequest):
    with pytest.raises(ValueError):
        searchSimilarChunks(MagicMock(), SUPABASE_URL, [])
    fakeRequest.assert_not_called()

def test_load_chunks_preserves_order(monkeypatch):
    row = {
        "chunk_id": "chunk_1",
        "document_id": "doc_1",
        "family_id": "doc_1",
        "version": "2022-12-14",
        "language": "EN",
        "doc_type": "regulation",
        "unit_type": "article",
        "label": "Article 26",
        "title": None,
        "headings": [],
        "page_start": 46,
        "page_end": 46,
        "text": "Test text",
        "embedding_text": "Test text",
        "chunker_version": "3",
        "text_hash": "test",
    }

    row2 = row.copy()
    row2["chunk_id"] = "chunk_2"

    fake = MagicMock(return_value=[row, row2])
    monkeypatch.setattr(vector_search, "searchTableRows", fake)

    result = vector_search.loadChunksByIds(
        MagicMock(), SUPABASE_URL, ["chunk_2", "chunk_1"]
    )

    assert len(result) == 2
    assert result[0].chunk_id == "chunk_2"
    assert result[1].chunk_id == "chunk_1"
    assert result[0].text == "Test text"


def test_load_chunks_empty_ids(monkeypatch):
    fake = MagicMock()
    monkeypatch.setattr(vector_search, "searchTableRows", fake)

    result = vector_search.loadChunksByIds(
        MagicMock(), SUPABASE_URL, []
    )

    assert result == []
    fake.assert_not_called()