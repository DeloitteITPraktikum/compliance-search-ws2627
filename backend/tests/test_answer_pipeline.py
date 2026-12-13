"""Model answers must cite the text we actually gave the model."""
import json

import pytest

from compliance_search.clients.openai.general_openai_api import OpenAIResponseError
from compliance_search.query.answer.answer_pipeline import parse_answer
from compliance_search.query.answer.prompt_check import TLPT_CHUNK
from compliance_search.query.retrieval.prompt_builder import REFUSAL_DE, REFUSAL_EN

SECOND = TLPT_CHUNK.model_copy(update={
    "chunk_id": "doc#recital#003#part-001", "page_start": 1, "page_end": 2,
    "label": "Recital 3", "text": "Rules for A & B\napply to both.",
})
HITS = [TLPT_CHUNK, SECOND]
SOURCE = {"passage": 1, "quote": "at least every 3 years"}
OTHER = {"passage": 2, "quote": "A &amp; B apply  to both."}


def test_valid_quote_matches_whitespace_and_escaped_text():
    response = parse_answer(json.dumps({"answer": "Both [2].", "sources": [OTHER]}), HITS)
    citation, = response.citations
    assert (citation.article, citation.quote) == ("Recital 3", "A & B apply to both.")


@pytest.mark.parametrize("refusal", [REFUSAL_DE, REFUSAL_EN])
def test_refusal_preserves_search_results(refusal):
    raw = json.dumps({"answer": refusal, "sources": []})
    response = parse_answer(raw, HITS)
    assert response.answer == refusal
    assert not response.citations and len(response.retrieved) == 2
    assert not parse_answer(raw, []).retrieved


@pytest.mark.parametrize("number", [0, -1, 3, True, 1.0, "1"])
def test_invalid_passage_never_leaves_a_dangling_claim(number):
    raw = json.dumps({"answer": "Claim [1].", "sources": [dict(SOURCE, passage=number)]})
    with pytest.raises(OpenAIResponseError):
        parse_answer(raw, HITS)


@pytest.mark.parametrize("quote", [None, "", "   ", 7, "every 2 years", SECOND.text])
def test_invalid_or_misattributed_quote(quote):
    raw = json.dumps({"answer": "Claim [1].", "sources": [dict(SOURCE, quote=quote)]})
    with pytest.raises(OpenAIResponseError):
        parse_answer(raw, HITS)


@pytest.mark.parametrize("data", [
    {}, [], {"answer": "Claim [1]."}, {"sources": []},
    {"answer": " ", "sources": []}, {"answer": "Claim", "sources": []},
    {"answer": "Claim", "sources": 1}, {"answer": "Claim", "sources": [None]},
    {"answer": "Claim [1].", "sources": [{"passage": 1}]},
    {"answer": REFUSAL_EN, "sources": [SOURCE]},
    {"answer": "Claim [1] [2].", "sources": [SOURCE]},
    {"answer": "Claim [1]. More [2, 3].", "sources": [SOURCE]},
    {"answer": "Claim [2].", "sources": [SOURCE, OTHER]},
    {"answer": "[1]", "sources": [SOURCE]},
])
def test_rejects_malformed_or_unsupported_answer(data):
    with pytest.raises(OpenAIResponseError):
        parse_answer(json.dumps(data), HITS)


def test_non_json_answer():
    with pytest.raises(OpenAIResponseError):
        parse_answer("Here is your answer.", HITS)
