"""Answer a question using the same retrieval and citations for HTTP and the terminal."""
import json

from compliance_search.clients.clients_config import load_database_api_settings, load_llm_settings
from compliance_search.clients.openai.embedding_api import create_embedding
from compliance_search.clients.openai.general_openai_api import OpenAIResponseError, create_openai_client
from compliance_search.clients.openai.llm_api import send_messages
from compliance_search.clients.rest.database_api import create_database_session
from compliance_search.models import AskResponse, Chunk, Citation, RetrievedPassage
from compliance_search.query.retrieval.prompt_builder import build_messages
from compliance_search.query.retrieval.vector_search import retrieve_passages


def answer_question(question: str) -> AskResponse:
    """Embed the question, retrieve passages and parse the model's answer."""
    database = load_database_api_settings()
    if not database.supabaseApiKey:
        raise RuntimeError("SUPABASE_API_KEY is missing.")
    with create_openai_client() as client:
        embedding = create_embedding(client, question)
        with create_database_session(database.supabaseApiKey) as session:
            chunks = retrieve_passages(session, database.supabaseUrl, embedding)
        messages = build_messages(question, chunks)
        raw_answer = send_messages(client, load_llm_settings(), messages)
    return parse_answer(raw_answer, chunks)


def parse_answer(raw_answer: str, chunks: list[Chunk]) -> AskResponse:
    """Wandelt die JSON-Antwort des LLM in ein AskResponse um.

    Die Passagennummern im LLM-JSON (``passage``) zeigen auf die Position in
    ``chunks`` (Nummer 1 = chunks[0]). Ungültige Nummern werden verworfen.

    Args:
        raw_answer: Der Text, den das LLM zurückgegeben hat (JSON).
        chunks: Die Chunks in derselben Reihenfolge wie die Passagen im Prompt.

    Returns:
        AskResponse mit Antworttext, Zitaten und den gefundenen Passagen.

    Raises:
        OpenAIResponseError: Wenn die Antwort kein gültiges JSON mit "answer" ist.
    """
    try:
        data = json.loads(raw_answer)
    except json.JSONDecodeError as error:
        raise OpenAIResponseError("The model did not return valid JSON.") from error
    if not isinstance(data, dict) or not isinstance(data.get("answer"), str):
        raise OpenAIResponseError("The model answer has no 'answer' text.")

    citations: list[Citation] = []
    for source in data.get("sources") or []:
        if not isinstance(source, dict):
            continue
        number = source.get("passage")
        # bool ist eine Unterklasse von int, deshalb ausschließen
        if isinstance(number, bool) or not isinstance(number, int) or not 1 <= number <= len(chunks):
            continue
        chunk = chunks[number - 1]
        citations.append(
            Citation(
                document_id=chunk.document_id,
                version=chunk.version,
                article=chunk.label,
                page=chunk.page_start,
                quote=str(source.get("quote", "")).strip(),
            )
        )

    retrieved = [RetrievedPassage(document_id=chunk.document_id, article=chunk.label) for chunk in chunks]
    return AskResponse(answer=data["answer"].strip(), citations=citations, retrieved=retrieved)
