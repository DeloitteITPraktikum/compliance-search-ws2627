"""Anfrage-Durchlauf für die Antwort auf eine Frage.

Ablauf:
1. Frage in ein Embedding umwandeln (Embedding-API).
2. Ähnlichste chunk_ids in Supabase suchen (match_chunks).
3. Die Chunks zu den IDs aus der Tabelle chunks laden.
4. System-Prompt, Passagen und Frage zu Chat-Nachrichten bauen.
5. An das LLM senden und die JSON-Antwort in ein AskResponse umwandeln.
"""
import json
import logging

from compliance_search.clients.clients_config import loadDatabaseApiSettings, loadLlmSettings
from compliance_search.clients.openai.embedding_api import createEmbedding
from compliance_search.clients.openai.general_openai_api import OpenAIResponseError, createOpenAIClient
from compliance_search.clients.openai.llm_api import sendMessages
from compliance_search.clients.rest.general_rest_api import startSession
from compliance_search.models import AskResponse, Chunk, Citation, RetrievedPassage
from compliance_search.query.retrieval.prompt_builder import buildMessages
from compliance_search.query.retrieval.vector_search import loadChunksByIds, searchSimilarChunks

logger = logging.getLogger(__name__)


def answer_question(question: str) -> AskResponse:
    """Beantwortet eine Frage aus den gespeicherten Dokumentpassagen.

    Args:
        question: Die Frage, bereits ohne führende und abschließende Leerzeichen.

    Returns:
        Antwort, Quellen und die gefundenen Passagen für die Antwortstruktur.

    Raises:
        OpenAIClientError: Wenn die Embedding- oder LLM-Anfrage fehlschlägt.
        requests.RequestException: Wenn Supabase nicht erreichbar ist.
        OpenAIResponseError: Wenn das LLM keine gültige JSON-Antwort liefert.
    """
    openaiClient = createOpenAIClient()
    llmSettings = loadLlmSettings()
    dbSettings = loadDatabaseApiSettings()

    embedding = createEmbedding(openaiClient, question)

    session = startSession(dbSettings.supabaseApiKey, headers={"apikey": dbSettings.supabaseApiKey})
    chunkIds = searchSimilarChunks(session, dbSettings.supabaseUrl, embedding)
    chunks = loadChunksByIds(session, dbSettings.supabaseUrl, chunkIds)
    logger.info("Retrieved %d chunks for question", len(chunks))

    messages = buildMessages(question, chunks)
    rawAnswer = sendMessages(openaiClient, llmSettings, messages)
    return parseAnswer(rawAnswer, chunks)


def parseAnswer(rawAnswer: str, chunks: list[Chunk]) -> AskResponse:
    """Wandelt die JSON-Antwort des LLM in ein AskResponse um.

    Die Passagennummern im LLM-JSON (``passage``) zeigen auf die Position in
    ``chunks`` (Nummer 1 = chunks[0]). Ungültige Nummern werden verworfen.

    Args:
        rawAnswer: Der Text, den das LLM zurückgegeben hat (JSON).
        chunks: Die Chunks in derselben Reihenfolge wie die Passagen im Prompt.

    Returns:
        AskResponse mit Antworttext, Zitaten und den gefundenen Passagen.

    Raises:
        OpenAIResponseError: Wenn die Antwort kein gültiges JSON mit "answer" ist.
    """
    try:
        data = json.loads(rawAnswer)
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
