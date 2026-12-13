import json

import pytest

from compliance_search.clients.openai.general_openai_api import OpenAIResponseError
from compliance_search.models import Chunk
from compliance_search.query.answer.answer_pipeline import parse_answer


def make_chunk(article: int, page: int = 46) -> Chunk:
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


CHUNKS = [make_chunk(26), make_chunk(11, page=20)]


# --- parse_answer -----------------------------------------------------------

def test_parse_answer_maps_passage_numbers_to_chunks():
    raw = json.dumps({
        "answer": "At least every 3 years [1].",
        "sources": [{"passage": 1, "quote": "at least every 3 years"}],
    })

    response = parse_answer(raw, CHUNKS)

    assert response.answer == "At least every 3 years [1]."
    assert len(response.citations) == 1
    citation = response.citations[0]
    assert citation.article == "Article 26"
    assert citation.page == 46
    assert citation.quote == "at least every 3 years"
    assert [p.article for p in response.retrieved] == ["Article 26", "Article 11"]


def test_parse_answer_drops_invalid_passage_numbers():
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

    response = parse_answer(raw, CHUNKS)

    assert [c.article for c in response.citations] == ["Article 11"]


def test_parse_answer_accepts_a_refusal_without_sources():
    raw = json.dumps({"answer": "The documents do not contain information on this question.", "sources": []})

    response = parse_answer(raw, CHUNKS)

    assert response.citations == []
    assert response.answer.startswith("The documents do not contain")


def test_parse_answer_rejects_text_that_is_not_json():
    with pytest.raises(OpenAIResponseError):
        parse_answer("Sure, here is the answer.", CHUNKS)


def test_parse_answer_rejects_json_without_answer_text():
    with pytest.raises(OpenAIResponseError):
        parse_answer(json.dumps({"sources": []}), CHUNKS)
