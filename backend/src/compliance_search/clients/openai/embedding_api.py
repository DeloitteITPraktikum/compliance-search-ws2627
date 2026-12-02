from collections.abc import Iterable

from openai import OpenAI
from openai.types import Embedding

from compliance_search.clients.openai.general_openai_api import (
    OpenAIClientError,
    runOpenAIRequest,
)
from compliance_search.clients.clients_config import loadEmbeddingSettings


def _orderedEmbeddings(
    data: list[Embedding],
    expectedCount: int,
) -> list[list[float]]:
    """Validate embedding response cardinality and restore input order.

    The embeddings endpoint may return items in an order different from the
    inputs. Their ``index`` values are checked to be exactly the integers from
    zero through ``expectedCount - 1`` before sorting.

    Args:
        data: Embedding objects returned by the API.
        expectedCount: Number of input texts in the corresponding request.

    Returns:
        The embedding vectors ordered by their input indexes.

    Raises:
        RuntimeError: If the response contains the wrong number of vectors or
            missing, duplicate, non-integer, or out-of-range indexes.
    """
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


def createEmbedding(
    client: OpenAI,
    text: str,
) -> list[float]:
    """Create one embedding vector for a non-empty text.

    The configured model is loaded from the environment, and the request is
    sent through :func:`runOpenAIRequest` for consistent API error handling.
    The returned vector's length must match the configured dimensions.

    Args:
        client: Configured OpenAI-compatible gateway client.
        text: Text to embed. It must be a non-empty string.

    Returns:
        A list of floating-point embedding values.

    Raises:
        TypeError: If ``text`` is not a string.
        ValueError: If ``text`` is empty or contains only whitespace.
        RuntimeError: If the gateway returns no vector, invalid indexes, or a
            vector with a different number of dimensions than configured.
        ValueError: If an environment variable for embedding settings cannot
            be parsed as an integer.
        OpenAIClientError: If the API request fails.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a string.")
    if not text.strip():
        raise ValueError("text must not be empty.")

    settings = loadEmbeddingSettings()
    result = runOpenAIRequest(
        client,
        settings.model,
        lambda: client.embeddings.create(
            model=settings.model,
            input=[text],
        ),
    )
    embeddings = _orderedEmbeddings(result.data, 1)

    embedding = embeddings[0]
    if len(embedding) != settings.dimensions:
        raise RuntimeError(
            f"Expected {settings.dimensions} embedding dimensions, "
            f"but received {len(embedding)}."
        )
    return embedding


def createEmbeddings(
    client: OpenAI,
    texts: Iterable[str],
) -> list[list[float]]:
    """Create embedding vectors for multiple texts in configured-size batches.

    The iterable is materialized once so it can be validated and split into
    requests. Empty input returns immediately without loading settings or
    contacting the API. Each response is reordered using its item indexes,
    then appended in the same order as the input texts.

    Args:
        client: Configured OpenAI-compatible gateway client.
        texts: Iterable of non-empty text strings to embed.

    Returns:
        A list of embedding vectors in input order. Every vector contains
        the configured number of values.

    Raises:
        TypeError: If an input item is not a string.
        ValueError: If an input text is empty or contains only whitespace.
        RuntimeError: If the gateway returns an unexpected vector count,
            invalid indexes, or a vector with invalid dimensions.
        ValueError: If an environment variable for embedding settings cannot
            be parsed as an integer.
        OpenAIClientError: If an API request fails.
    """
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
        result = runOpenAIRequest(
            client,
            settings.model,
            lambda: client.embeddings.create(
                model=settings.model,
                input=batch,
            ),
        )

        batchEmbeddings = _orderedEmbeddings(result.data, len(batch))
        for embedding in batchEmbeddings:
            if len(embedding) != settings.dimensions:
                raise RuntimeError(
                    f"Expected {settings.dimensions} embedding dimensions, "
                    f"but received {len(embedding)}."
                )
        embeddingList.extend(batchEmbeddings)

    return embeddingList


def embeddingDimensions() -> int:
    """Return the configured number of dimensions per embedding vector.

    The value is read from the current environment-backed embedding settings;
    no API request is made.

    Returns:
        The configured embedding dimensions.

    Raises:
        ValueError: If ``EMBEDDING_DIMENSIONS`` is not a valid integer.
    """
    return loadEmbeddingSettings().dimensions
