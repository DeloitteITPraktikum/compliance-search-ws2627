"""Create embeddings for a question or a collection of document passages."""
from collections.abc import Iterable

from openai import OpenAI
from openai.types import Embedding

from compliance_search.clients.clients_config import EmbeddingSettings, load_embedding_settings
from compliance_search.clients.openai.general_openai_api import run_openai_request


def _ordered_embeddings(data: list[Embedding], expectedCount: int) -> list[list[float]]:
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


def _embed_batch(client: OpenAI, texts: list[str], settings: EmbeddingSettings) -> list[list[float]]:
    """Send one request and check that every vector fits the configured search index."""
    result = run_openai_request(
        client,
        settings.model,
        lambda: client.embeddings.create(model=settings.model, input=texts),
    )
    vectors = _ordered_embeddings(result.data, len(texts))
    for vector in vectors:
        if len(vector) != settings.dimensions:
            raise RuntimeError(
                f"Expected {settings.dimensions} embedding dimensions, "
                f"but received {len(vector)}."
            )
    return vectors


def create_embedding(client: OpenAI, text: str) -> list[float]:
    """Embed a single non-empty text in one request."""
    if not isinstance(text, str):
        raise TypeError("text must be a string.")
    if not text.strip():
        raise ValueError("text must not be empty.")

    return _embed_batch(client, [text], load_embedding_settings())[0]


def create_embeddings(client: OpenAI, texts: Iterable[str]) -> list[list[float]]:
    """Validate all inputs before sending batches and return vectors in input order."""
    textList = list(texts)
    if not textList:
        return []
    if any(not isinstance(text, str) for text in textList):
        raise TypeError("Every input text must be a string.")
    if any(not text.strip() for text in textList):
        raise ValueError("Input texts must not be empty.")

    settings = load_embedding_settings()
    embeddingList: list[list[float]] = []
    for start in range(0, len(textList), settings.batchSize):
        batch = textList[start:start + settings.batchSize]
        embeddingList.extend(_embed_batch(client, batch, settings))
    return embeddingList
