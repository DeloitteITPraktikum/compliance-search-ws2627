import pytest

from compliance_search.processing.chunks import Chunk
from compliance_search.retrieval.prompt_builder import (
    SYSTEM_PROMPT,
    buildMessages,
    buildUserMessage,
    formatChunk,
)


def makeChunk(article: int, part: int = 1, pageStart: int = 46, pageEnd: int = 46) -> Chunk:
    """Small test chunk, only the fields the prompt builder uses matter."""
    return Chunk(
        chunk_id=f"32022R2554_EN#article#{article}#part-{part}",
        document_id="32022R2554_EN",
        family_id="32022R2554",
        version="2022-12-14",
        language="EN",
        doc_type="regulation",
        unit_type="article",
        label=f"Article {article}",
        title=None,
        headings=[],
        page_start=pageStart,
        page_end=pageEnd,
        text=f"Text of article {article} part {part}.",
        embedding_text="",
        chunker_version="test",
        text_hash="",
    )


def test_format_chunk_contains_number_source_and_text():
    result = formatChunk(1, makeChunk(26))

    assert result.startswith('<passage id="1" source="32022R2554_EN#article#26#part-1"')
    assert 'document="32022R2554_EN"' in result
    assert 'version="2022-12-14"' in result
    assert 'article="Article 26"' in result
    assert 'pages="46"' in result
    assert "Text of article 26 part 1." in result
    assert result.endswith("</passage>")


def test_format_chunk_shows_page_range():
    result = formatChunk(1, makeChunk(26, pageStart=46, pageEnd=47))

    assert 'pages="46-47"' in result


def test_user_message_numbers_chunks_in_order():
    message = buildUserMessage("How often?", [makeChunk(26), makeChunk(27)])

    assert message.index('id="1"') < message.index('id="2"')
    assert 'id="1" source="32022R2554_EN#article#26#part-1"' in message
    assert 'id="2" source="32022R2554_EN#article#27#part-1"' in message


def test_parts_of_same_article_get_different_sources():
    message = buildUserMessage("How often?", [makeChunk(26, part=1), makeChunk(26, part=2)])

    assert 'source="32022R2554_EN#article#26#part-1"' in message
    assert 'source="32022R2554_EN#article#26#part-2"' in message


def test_user_message_ends_with_question_and_json_hint():
    message = buildUserMessage("  How often?  ", [makeChunk(26)])

    assert message.endswith("<question>How often?</question>\n\nAnswer in JSON.")


@pytest.mark.parametrize("question", ["", "   "])
def test_empty_question_raises(question):
    with pytest.raises(ValueError):
        buildUserMessage(question, [makeChunk(26)])


def test_build_messages_uses_central_system_prompt():
    messages = buildMessages("How often?", [makeChunk(26)])

    assert [m["role"] for m in messages] == ["system", "user"]
    assert messages[0]["content"] == SYSTEM_PROMPT
    assert "<question>How often?</question>" in messages[1]["content"]