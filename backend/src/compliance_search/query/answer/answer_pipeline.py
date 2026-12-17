"""Answer a question using the same retrieval and citations for HTTP and the terminal."""
import re
from xml.sax.saxutils import unescape

from pydantic import BaseModel, StrictInt, ValidationError

from compliance_search.clients.clients_config import load_database_api_settings, load_llm_settings
from compliance_search.clients.openai.embedding_api import create_embedding
from compliance_search.clients.openai.general_openai_api import OpenAIResponseError, create_openai_client
from compliance_search.clients.openai.llm_api import send_messages
from compliance_search.clients.rest.database_api import create_database_session
from compliance_search.models import AskResponse, Chunk, Citation, RetrievedPassage
from compliance_search.query.retrieval.prompt_builder import REFUSAL_DE, REFUSAL_EN, build_messages
from compliance_search.query.retrieval.vector_search import retrieve_passages

PASSAGE_MARKER = re.compile(r"\[[1-9][0-9]*\]")
# Keep signs, grouped thousands and decimal separators together, e.g. −1 500,25.
WORD_OR_NUMBER = re.compile(r"[+−-]?\d+(?: \d{3}\b)*(?:[.,]\d+)*\w*|\w+")


def answer_question(question: str) -> AskResponse:
    """Embed the question, retrieve passages and validate the model's answer."""
    database = load_database_api_settings()
    if not database.supabaseApiKey:
        raise RuntimeError("SUPABASE_API_KEY is missing.")
    with create_openai_client() as client:
        embedding = create_embedding(client, question)
        with create_database_session(database.supabaseApiKey) as session:
            chunks = retrieve_passages(session, database.supabaseUrl, embedding)
        messages = build_messages(question, chunks)
        raw_answer = send_messages(client, load_llm_settings(), messages, ANSWER_FORMAT)
    return parse_answer(raw_answer, chunks)


class ModelSource(BaseModel):
    passage: StrictInt
    quote: str


class ModelAnswer(BaseModel):
    answer: str
    sources: list[ModelSource]


# JSON schema for the gateway.It must describe the same fields as
# ModelAnswer. "strict" makes the model unable to produce any other shape.
ANSWER_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "compliance_answer",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "answer": {"type": "string"},
                "sources": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "passage": {"type": "integer"},
                            "quote": {"type": "string"},
                        },
                        "required": ["passage", "quote"],
                        "additionalProperties": False,
                    },
                },
            },
            "required": ["answer", "sources"],
            "additionalProperties": False,
        },
    },
}


def verified_quote(quote: str, chunk: Chunk) -> str:
    """Match whole words and numbers, allowing whitespace and the prompt's XML escaping."""
    text = " ".join(chunk.text.split())
    quote = " ".join(quote.split())
    if not quote:
        raise OpenAIResponseError("The quote is empty.")

    # Neither edge of the quote may fall inside a word or number. A later
    # occurrence can still be valid, as in "usually 15 days, sometimes 5 days".
    inside_tokens = {
        position
        for token in WORD_OR_NUMBER.finditer(text)
        for position in range(token.start() + 1, token.end())
    }
    for candidate in (quote, unescape(quote)):
        start = text.find(candidate)
        while start != -1:
            if start not in inside_tokens and start + len(candidate) not in inside_tokens:
                return candidate
            start = text.find(candidate, start + 1)
    raise OpenAIResponseError("The quote is absent from the cited passage.")


def parse_answer(raw_answer: str, chunks: list[Chunk]) -> AskResponse:
    """Reject unsupported answers. Public markers index citations, not retrieval ranks."""
    try:
        result = ModelAnswer.model_validate_json(raw_answer)
    except ValidationError as error:
        raise OpenAIResponseError("Invalid answer JSON or source fields.") from error

    answer = result.answer.strip()
    retrieved = [RetrievedPassage(document_id=c.document_id, article=c.label) for c in chunks]
    if answer in (REFUSAL_EN, REFUSAL_DE):
        if result.sources:
            raise OpenAIResponseError("A refusal must have no sources.")
        return AskResponse(answer=answer, citations=[], retrieved=retrieved)

    citations: list[Citation] = []
    markers: dict[str, list[str]] = {}
    seen_quotes = set()
    for source in result.sources:
        number = source.passage
        if not 1 <= number <= len(chunks):
            raise OpenAIResponseError("Invalid passage number.")
        chunk = chunks[number - 1]
        quote = verified_quote(source.quote, chunk)
        if (number, quote) in seen_quotes:
            continue
        seen_quotes.add((number, quote))
        citation = Citation(
            document_id=chunk.document_id,
            version=chunk.version,
            article=chunk.label,
            page_start=chunk.page_start,
            page_end=chunk.page_end,
            quote=quote,
        )
        # One passage can support multiple claims with different verbatim quotes.
        # The model only supplies passage IDs, so keep all its verified quotes together.
        citations.append(citation)
        markers.setdefault(f"[{number}]", []).append(f"[{len(citations)}]")

    # Square brackets in the answer are reserved for complete passage markers.
    prose = PASSAGE_MARKER.sub("", answer)
    if "[" in prose or "]" in prose:
        raise OpenAIResponseError("Malformed source marker in the answer.")
    if not citations or not prose.strip() or set(PASSAGE_MARKER.findall(answer)) != set(markers):
        raise OpenAIResponseError("The answer and its source markers do not agree.")

    answer = PASSAGE_MARKER.sub(lambda match: " ".join(markers[match[0]]), answer)
    return AskResponse(answer=answer, citations=citations, retrieved=retrieved)
