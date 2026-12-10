import json
from unittest.mock import MagicMock

import pytest

from compliance_search.clients.openai.general_openai_api import OpenAIResponseError
from compliance_search.models import Chunk
from compliance_search.query.answer import answer_pipeline
from compliance_search.query.answer.answer_pipeline import answer_question, parseAnswer
from compliance_search.query.retrieval import vector_search
from compliance_search.query.retrieval.vector_search import loadChunksByIds


def makeChunk(article: int, page: int = 46) -> Chunk:
    return Chunk(
        chunk_id=f"32022R2554_EN#article#{article}#part-1",
        document_id="32022R2554_EN",
        family_id="32022R2554",
        version="2022-12-14",
        language="EN",
        doc_type="regulation",
        unit_type="article",
        label=f"Article {article}",
        title="Title",
        headings=[],
        page_start=page,
        page_end=page,
        text=f"text of article {article}",
        embedding_text=f"text of article {article}",
        chunker_version="3",
        text_hash="hash",
    )


CHUNKS = [makeChunk(26), makeChunk(11, page=20)]


# --- parseAnswer -----------------------------------------------------------

def test_parseAnswer_maps_passage_numbers_to_chunks():
    raw = json.dumps({
        "answer": "At least every 3 years [1].",
        "sources": [{"passage": 1, "quote": "at least every 3 years"}],
    })

    response = parseAnswer(raw, CHUNKS)

    assert response.answer == "At least every 3 years [1]."
    assert len(response.citations) == 1
    citation = response.citations[0]
    assert citation.article == "Article 26"
    assert citation.page == 46
    assert citation.quote == "at least every 3 years"
    assert [p.article for p in response.retrieved] == ["Article 26", "Article 11"]


def test_parseAnswer_drops_invalid_passage_numbers():
    raw = json.dumps({
        "answer": "x",
        "sources": [
            {"passage": 0, "quote": "a"},
            {"passage": 9, "quote": "b"},
            {"passage": True, "quote": "c"},
            {"passage": "1", "quote": "d"},
            {"passage": 2, "quote": "e"},
        ],
    })

    response = parseAnswer(raw, CHUNKS)

    assert [c.article for c in response.citations] == ["Article 11"]


def test_parseAnswer_accepts_a_refusal_without_sources():
    raw = json.dumps({"answer": "The documents do not contain information on this question.", "sources": []})

    response = parseAnswer(raw, CHUNKS)

    assert response.citations == []
    assert response.answer.startswith("The documents do not contain")


def test_parseAnswer_rejects_text_that_is_not_json():
    with pytest.raises(OpenAIResponseError):
        parseAnswer("Sure, here is the answer.", CHUNKS)


def test_parseAnswer_rejects_json_without_answer_text():
    with pytest.raises(OpenAIResponseError):
        parseAnswer(json.dumps({"sources": []}), CHUNKS)


# --- loadChunksByIds -------------------------------------------------------

def test_loadChunksByIds_keeps_the_search_order(monkeypatch):
    rows = [makeChunk(11).model_dump(), makeChunk(26).model_dump()]
    rows[0]["embedding_vector"] = [0.1, 0.2]  # zusätzliche Spalte, wird ignoriert
    fake = MagicMock(return_value=rows)
    monkeypatch.setattr(vector_search, "searchTableRows", fake)

    ids = [makeChunk(26).chunk_id, makeChunk(11).chunk_id]
    chunks = loadChunksByIds(MagicMock(), "https://test.supabase.co", ids)

    assert [c.label for c in chunks] == ["Article 26", "Article 11"]
    _, _, table, filters = fake.call_args.args[:4]
    assert table == "chunks"
    assert filters["chunk_id"].startswith("in.(") and '"' in filters["chunk_id"]


def test_loadChunksByIds_returns_nothing_for_no_ids(monkeypatch):
    fake = MagicMock()
    monkeypatch.setattr(vector_search, "searchTableRows", fake)

    assert loadChunksByIds(MagicMock(), "https://test.supabase.co", []) == []
    fake.assert_not_called()


# --- answer_question (alles gemockt) --------------------------------------

def test_answer_question_runs_the_whole_chain(monkeypatch):
    monkeypatch.setattr(answer_pipeline, "createOpenAIClient", lambda: "openai-client")
    monkeypatch.setattr(answer_pipeline, "loadLlmSettings", lambda: "llm-settings")
    monkeypatch.setattr(
        answer_pipeline, "loadDatabaseApiSettings",
        lambda: MagicMock(supabaseUrl="https://test.supabase.co", supabaseApiKey="key"),
    )
    monkeypatch.setattr(answer_pipeline, "startSession", lambda key, headers=None: "session")
    embed = MagicMock(return_value=[0.1, 0.2])
    monkeypatch.setattr(answer_pipeline, "createEmbedding", embed)
    search = MagicMock(return_value=[c.chunk_id for c in CHUNKS])
    monkeypatch.setattr(answer_pipeline, "searchSimilarChunks", search)
    load = MagicMock(return_value=CHUNKS)
    monkeypatch.setattr(answer_pipeline, "loadChunksByIds", load)
    llm = MagicMock(return_value=json.dumps({
        "answer": "At least every 3 years [1].",
        "sources": [{"passage": 1, "quote": "at least every 3 years"}],
    }))
    monkeypatch.setattr(answer_pipeline, "sendMessages", llm)

    response = answer_question("How often must TLPT run?")

    embed.assert_called_once_with("openai-client", "How often must TLPT run?")
    search.assert_called_once_with("session", "https://test.supabase.co", [0.1, 0.2])
    load.assert_called_once_with("session", "https://test.supabase.co", [c.chunk_id for c in CHUNKS])
    messages = llm.call_args.args[2]
    assert messages[0]["role"] == "system"
    assert 'source="32022R2554_EN#article#26#part-1"' in messages[1]["content"]
    assert "<question>How often must TLPT run?</question>" in messages[1]["content"]
    assert response.citations[0].article == "Article 26"
