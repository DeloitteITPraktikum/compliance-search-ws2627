"""Create embeddings for a question or a collection of document passages."""
from collections.abc import Iterable

from openai import OpenAI
from openai.types import Embedding

from compliance_search.clients.clients_config import EmbeddingSettings, loadEmbeddingSettings
from compliance_search.clients.openai.general_openai_api import runOpenAIRequest


def _orderedEmbeddings(data: list[Embedding], expectedCount: int) -> list[list[float]]:
    """The gateway can reorder results. Require one index per input before sorting."""
    if len(data) != expectedCount:
        raise RuntimeError(
            f"The embedding API returned {len(data)} vectors "
            f"for {expectedCount} input texts."
        )

    indexes = [item.index for item in data]
    if (
        any(not isinstance(index, int) or isinstance(index, bool) for index in indexes)
        or sorted(indexes) != list(range(expectedCount))
    ):
        raise RuntimeError(
            "The embedding API returned missing, duplicate, or invalid vector indexes."
        )

    return [item.embedding for item in sorted(data, key=lambda item: item.index)]


def _embedBatch(client: OpenAI, texts: list[str], settings: EmbeddingSettings) -> list[list[float]]:
    """Send one request and check that every vector fits the configured search index."""
    result = runOpenAIRequest(
        client,
        settings.model,
        lambda: client.embeddings.create(model=settings.model, input=texts),
    )
    vectors = _orderedEmbeddings(result.data, len(texts))
    for vector in vectors:
        if len(vector) != settings.dimensions:
            raise RuntimeError(
                f"Expected {settings.dimensions} embedding dimensions, "
                f"but received {len(vector)}."
            )
    return vectors


def createEmbedding(client: OpenAI, text: str) -> list[float]:
    """Embed a single non-empty text in one request."""
    if not isinstance(text, str):
        raise TypeError("text must be a string.")
    if not text.strip():
        raise ValueError("text must not be empty.")

    return _embedBatch(client, [text], loadEmbeddingSettings())[0]


def createEmbeddings(client: OpenAI, texts: Iterable[str]) -> list[list[float]]:
    """Validate all inputs before sending batches and return vectors in input order."""
    textList = list(texts)
    if not textList:
        return []
    if any(not isinstance(text, str) for text in textList):
        raise TypeError("Every input text must be a string.")
    if any(not text.strip() for text in textList):
        raise ValueError("Input texts must not be empty.")

    settings = loadEmbeddingSettings()
    embeddingList: list[list[float]] = []
    for start in range(0, len(textList), settings.batchSize):
        batch = textList[start:start + settings.batchSize]
        embeddingList.extend(_embedBatch(client, batch, settings))
    return embeddingList
