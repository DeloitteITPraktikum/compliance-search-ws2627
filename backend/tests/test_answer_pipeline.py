"""Model answers must cite the text we actually gave the model."""
import json

import pytest

from compliance_search.clients.openai.general_openai_api import OpenAIResponseError
from compliance_search.query.answer.answer_pipeline import parse_answer
from compliance_search.query.answer.firstanswer import print_response
from compliance_search.query.answer.prompt_check import TLPT_CHUNK
from compliance_search.query.retrieval.prompt_builder import REFUSAL_DE, REFUSAL_EN

SECOND = TLPT_CHUNK.model_copy(update={
    "chunk_id": "doc#recital#003#part-001", "page_start": 1, "page_end": 2,
    "label": "Recital 3", "text": "Rules for A & B\napply to both.",
})
HITS = [TLPT_CHUNK, SECOND]
SOURCE = {"passage": 1, "quote": "at least every 3 years"}
OTHER = {"passage": 2, "quote": "A &amp; B apply  to both."}


def test_only_second_passage_is_cited_with_its_full_page_range(capsys):
    raw = json.dumps({"answer": "Both [2].", "sources": [OTHER]})
    response = parse_answer(raw, HITS)
    assert response.answer == "Both [1]."
    assert [p.article for p in response.retrieved] == ["Article 26", "Recital 3"]
    citation, = response.citations
    assert (citation.page_start, citation.page_end) == (1, 2)
    assert (citation.article, citation.quote) == ("Recital 3", "A & B apply to both.")
    print_response("EN", response)
    output = capsys.readouterr().out
    assert "Both [1]." in output and "[1] 32022R2554_EN" in output and "Recital 3, S. 1–2" in output


def test_terminal_shows_a_single_page_once(capsys):
    response = parse_answer(json.dumps({"answer": "Testing [1].", "sources": [SOURCE]}), HITS)
    print_response("EN", response)
    assert "Article 26, S. 46\n" in capsys.readouterr().out


def test_reordered_sources_and_repeated_markers_are_renumbered_once():
    raw = json.dumps({"answer": "Both [2]. Testing [1] [2].", "sources": [OTHER, SOURCE]})
    response = parse_answer(raw, HITS)
    assert response.answer == "Both [1]. Testing [2] [1]."
    assert response.citations[1].page_start == response.citations[1].page_end == 46
    assert response.citations[1].version == TLPT_CHUNK.version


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


@pytest.mark.parametrize(("text", "quote"), [
    ("Report within 15 days.", "5 days"),
    ("Report within 15 days.", "Report within 1"),
    ("A rate of 2.5 percent.", "5 percent"),
    ("Der Satz beträgt 2,5 Prozent.", "Der Satz beträgt 2"),
    ("The rate is 2.5 percent.", "The rate is 2."),
    ("The rate is 2.5 percent.", ".5 percent"),
    ("A rate of -5 percent.", "5 percent"),
    ("A rate of −5 percent.", "5 percent"),
    ("The fine is 1\u202f500 EUR.", "500 EUR"),
    ("The fine is 1 500 EUR.", "The fine is 1"),
    ("Testing is infrequent.", "frequent"),
    ("Die Prüfungen beginnen.", "Die Prüfung"),
])
def test_quote_cannot_cut_through_a_word_or_number(text, quote):
    chunk = TLPT_CHUNK.model_copy(update={"text": text})
    raw = json.dumps({"answer": "Claim [1].", "sources": [dict(SOURCE, quote=quote)]})
    with pytest.raises(OpenAIResponseError):
        parse_answer(raw, [chunk])


@pytest.mark.parametrize(("text", "quote"), [
    ("Usually 15 days, sometimes 5 days.", "5 days"),
    ("Der Satz beträgt 2,5 Prozent.", "2,5 Prozent"),
    ("The balance is −1\u00a0500.25 EUR.", "−1 500.25 EUR"),
    ("See Annex 1 2026 edition.", "2026 edition"),
    ("See Article 26a.", "Article 26a"),
    ("See Article 26(1).", "(1)"),
    ("The term is “A+B”.", "A+B"),
])
def test_quote_accepts_complete_occurrences_and_literal_punctuation(text, quote):
    chunk = TLPT_CHUNK.model_copy(update={"text": text})
    raw = json.dumps({"answer": "Claim [1].", "sources": [dict(SOURCE, quote=quote)]})
    assert parse_answer(raw, [chunk]).citations[0].quote == quote


@pytest.mark.parametrize("marker", [
    "[-1]", "[ 99 ]", "[99", "99]", "[[1]]", "[1]]", "[1, 2]", "[01]", "[1\n2]",
])
def test_valid_marker_does_not_hide_a_malformed_one(marker):
    raw = json.dumps({"answer": f"Testing [1]. More {marker}.", "sources": [SOURCE]})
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


def test_two_quotes_from_one_passage_keep_both_references_without_duplicates():
    raw = json.dumps({
        "answer": "Findings [1].",
        "sources": [SOURCE, SOURCE, {"passage": 1, "quote": "advanced testing by means of TLPT"}],
    })
    response = parse_answer(raw, HITS)
    assert response.answer == "Findings [1] [2]."
    assert [citation.quote for citation in response.citations] == [
        SOURCE["quote"], "advanced testing by means of TLPT",
    ]
