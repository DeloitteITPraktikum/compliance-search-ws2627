"""First answer flow using the question embedding API."""

from compliance_search.models import AskResponse, Citation, RetrievedPassage
from compliance_search.question.question_retrieval import retrieve_question
from compliance_search.clients.openai.general_openai_api import createOpenAIClient

import json

import re

from compliance_search.answer.prompts import (
    SYSTEM_PROMPT,
    build_user_message,
    REFUSAL_DE,
    REFUSAL_EN,
)
from compliance_search.clients.clients_config import loadLlmSettings
from compliance_search.clients.openai.llm_api import sendPrompt

from openai import OpenAI
from compliance_search.clients.clients_config import loadDatabaseApiSettings
from compliance_search.clients.openai.embedding_api import createEmbeddings
from compliance_search.clients.rest.general_rest_api import startSession
from compliance_search.processing.chunks import Chunk
from compliance_search.retrieval.vector_search import (
    searchSimilarChunks,
    loadChunksByIds,
)

def retrieve_chunks(question: str, client: OpenAI) -> list[Chunk]:
    settings = loadDatabaseApiSettings()
    embedding = createEmbeddings(client, [question])[0]

    with startSession(
        settings.supabaseApiKey,
        headers={"apikey": settings.supabaseApiKey}
    ) as session:
        chunkIds = searchSimilarChunks(
            session, settings.supabaseUrl, embedding
        )

        chunks = loadChunksByIds(
            session, settings.supabaseUrl, chunkIds
        )

    return chunks


def generate_answer(question: str, chunks: list[Chunk], client: OpenAI) -> dict:
    settings = loadLlmSettings()
    prompt = build_user_message(question, chunks)

    response = sendPrompt(
        client, settings, prompt, systemPrompt=SYSTEM_PROMPT
    )

    result = json.loads(response)
    return result


def build_citations(sources: list[dict], chunks: list[Chunk]) -> list[Citation]:
    citations = []

    for source in sources:
        passage = source["passage"]
        quote = source["quote"]

        if type(passage) is not int:
            raise ValueError("Invalid passage number")

        if passage < 1 or passage > len(chunks):
            raise ValueError("Passage not found")

        chunk = chunks[passage - 1]

        if not isinstance(quote, str) or not quote.strip():
            raise ValueError("Invalid quote")

        if quote not in chunk.text:
            raise ValueError("Quote not found in chunk")

        page = None

        if chunk.page_start == chunk.page_end:
            page = chunk.page_start

        citation = Citation(
            document_id=chunk.document_id,
            version=chunk.version,
            article=chunk.label,
            page=page,
            quote=quote
        )

        citations.append(citation)

    return citations

def answer_question(question: str) -> AskResponse:
    client = createOpenAIClient()

    chunks = retrieve_chunks(question, client)
    result = generate_answer(question, chunks, client)

    answer = result["answer"]
    sources = result["sources"]

    if not isinstance(answer, str) or not answer.strip():
        raise ValueError("Invalid answer")

    if not isinstance(sources, list):
        raise ValueError("Invalid sources")

    citations = build_citations(sources, chunks)

    references = re.findall(r"\[(\d+)\]", answer)

    passageNumbers = []

    for source in sources:
        passageNumbers.append(source["passage"])

    for reference in references:
        if int(reference) not in passageNumbers:
            raise ValueError("Invalid source reference")

    if answer in (REFUSAL_DE, REFUSAL_EN):
        if citations:
            raise ValueError("Refusal contains citations")
    elif not citations:
        raise ValueError("Answer without citations")

    retrieved = []

    for chunk in chunks:
        passage = RetrievedPassage(
            document_id=chunk.document_id,
            article=chunk.label
        )
        retrieved.append(passage)

    return AskResponse(
        answer=answer,
        citations=citations,
        retrieved=retrieved
    )


def answer_from_terminal() -> tuple[str, AskResponse]:
    """Read a question from the terminal and create its first answer response."""
    language, request = retrieve_question()
    return language, answer_question(request.question)


if __name__ == "__main__":
    language, response = answer_from_terminal()
    print(f"\nLanguage: {language}")
    print(f"Answer: {response.answer}")
