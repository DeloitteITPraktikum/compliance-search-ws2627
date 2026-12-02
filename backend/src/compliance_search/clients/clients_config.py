"""Configuration for OpenAI-compatible clients."""

import math
import os
from dataclasses import dataclass, field

DEFAULT_GATEWAY_URL = "https://tud-llm.pgoell.com/v1"
DEFAULT_DOCUMENT_API_URL = "https://tud-docs.pgoell.com"
DEFAULT_DATABASE_API_URL = "https://lnzvigpjsxzxdlndesdb.supabase.co"
DEFAULT_LLM_MODEL = "gpt-6-luna"
DEFAULT_LLM_REASONING_EFFORT = "low"
DEFAULT_TIMEOUT_SECONDS = 60.0
DEFAULT_MAX_RETRIES = 2
DEFAULT_EMBEDDING_MODEL = "qwen3-embedding"
DEFAULT_EMBEDDING_BATCH_SIZE = 150
DEFAULT_EMBEDDING_DIMENSIONS = 1024


@dataclass(frozen=True)
class OpenAIClientSettings:
    """Resolved parameters for constructing an OpenAI-compatible SDK client.

    Attributes:
        apiKey: Credential supplied to the SDK; excluded from ``repr`` to
            reduce accidental disclosure in logs.
        baseUrl: API-compatible gateway base URL.
        timeoutSeconds: Positive finite request timeout in seconds.
        maxRetries: Number of SDK retries for retryable failures.
    """

    apiKey: str = field(repr=False)
    baseUrl: str
    timeoutSeconds: float
    maxRetries: int


@dataclass(frozen=True)
class LlmSettings:
    """Environment-backed settings for chat completion requests.

    Attributes:
        apiKey: Gateway credential; excluded from ``repr``.
        baseUrl: API-compatible gateway base URL.
        model: Chat model identifier sent to the gateway.
        reasoningEffort: Reasoning-effort setting sent with chat requests.
        timeoutSeconds: Request timeout in seconds.
        maxRetries: Retry count configured for OpenAI-compatible requests.
    """

    apiKey: str = field(repr=False)
    baseUrl: str
    model: str
    reasoningEffort: str
    timeoutSeconds: float
    maxRetries: int


@dataclass(frozen=True)
class EmbeddingSettings:
    """Environment-backed settings for embedding generation.

    Attributes:
        model: Embedding model identifier sent to the gateway.
        batchSize: Maximum number of texts sent in one request.
        dimensions: Expected number of values in every returned vector.
    """

    model: str
    batchSize: int
    dimensions: int


@dataclass(frozen=True)
class DocumentApiSettings:
    """Resolved connection settings for the document API.

    Attributes:
        docsUrl: Document API base URL.
        gatewayKey: Optional gateway credential; excluded from ``repr``.
    """

    docsUrl: str
    gatewayKey: str | None = field(repr=False)


@dataclass(frozen=True)
class DatabaseApiSettings:
    """Resolved connection settings for Supabase REST and Storage APIs.

    Attributes:
        supabaseUrl: Supabase project base URL.
        supabaseApiKey: Optional API credential; excluded from ``repr``.
    """

    supabaseUrl: str
    supabaseApiKey: str | None = field(repr=False)


def loadDocumentApiSettings() -> DocumentApiSettings:
    """Resolve document API settings from environment variables.

    Reads ``DOCS_URL`` and ``GATEWAY_KEY``. The URL falls back to
    :data:`DEFAULT_DOCUMENT_API_URL`; the key remains ``None`` if it is unset.
    No network request or credential validation is performed.

    Returns:
        Immutable settings containing the document API URL and optional key.
    """
    return DocumentApiSettings(
        docsUrl=os.environ.get("DOCS_URL", DEFAULT_DOCUMENT_API_URL),
        gatewayKey=os.environ.get("GATEWAY_KEY"),
    )


def loadDatabaseApiSettings() -> DatabaseApiSettings:
    """Resolve Supabase settings from environment variables.

    Reads ``SUPABASE_URL`` and ``SUPABASE_API_KEY``. The URL falls back to
    :data:`DEFAULT_DATABASE_API_URL`; the key remains ``None`` if it is unset.
    No network request or credential validation is performed.

    Returns:
        Immutable settings containing the Supabase URL and optional API key.
    """
    return DatabaseApiSettings(
        supabaseUrl=os.environ.get("SUPABASE_URL", DEFAULT_DATABASE_API_URL),
        supabaseApiKey=os.environ.get("SUPABASE_API_KEY"),
    )


def loadOpenAIClientSettings(
    apiKey: str | None = None,
    baseUrl: str | None = None,
    timeout: float | None = None,
    maxRetries: int | None = None,
) -> OpenAIClientSettings:
    """Resolve OpenAI SDK settings, preferring explicit overrides.

    The API key and defaults are read from ``GATEWAY_KEY``, ``GATEWAY_URL``,
    ``LLM_TIMEOUT_SECONDS`` and ``OPENAI_MAX_RETRIES``. Explicit arguments
    override their corresponding environment values. Timeout must be finite
    and greater than zero, and retries must be non-negative.

    Args:
        apiKey: Optional API key override. If omitted or empty,
            ``GATEWAY_KEY`` is used.
        baseUrl: Optional gateway URL override. If omitted or empty,
            ``GATEWAY_URL`` or :data:`DEFAULT_GATEWAY_URL` is used.
        timeout: Optional timeout override in seconds.
        maxRetries: Optional SDK retry-count override.

    Returns:
        Immutable, validated client settings. The API key is hidden from repr.

    Raises:
        RuntimeError: If no API key is available.
        ValueError: If the timeout is non-finite or not positive, retries are
            negative, or an environment value cannot be converted to its
            expected numeric type.
    """
    key = apiKey or os.environ.get("GATEWAY_KEY")
    if not key:
        raise RuntimeError("GATEWAY_KEY is missing! Set it in setup/.env.")
    timeoutSeconds = (
        timeout
        if timeout is not None
        else float(os.environ.get("LLM_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT_SECONDS)))
    )
    if not math.isfinite(timeoutSeconds) or timeoutSeconds <= 0:
        raise ValueError("timeout must be a finite number greater than zero.")
    retries = (
        int(os.environ.get("OPENAI_MAX_RETRIES", str(DEFAULT_MAX_RETRIES)))
        if maxRetries is None
        else maxRetries
    )
    if retries < 0:
        raise ValueError("maxRetries must not be negative.")

    return OpenAIClientSettings(
        apiKey=key,
        baseUrl=baseUrl or os.environ.get("GATEWAY_URL", DEFAULT_GATEWAY_URL),
        timeoutSeconds=timeoutSeconds,
        maxRetries=retries,
    )


def loadLlmSettings() -> LlmSettings:
    """Load chat-completion settings from the current environment.

    Reads ``GATEWAY_KEY``, ``GATEWAY_URL``, ``LLM_MODEL``,
    ``LLM_REASONING_EFFORT``, ``LLM_TIMEOUT_SECONDS`` and ``LLM_MAX_RETRIES``.
    Missing optional values use the module defaults. Unlike
    :func:`loadOpenAIClientSettings`, this loader does not validate that the
    timeout is positive or the retry count is non-negative.

    Returns:
        Immutable chat settings with the credential hidden from repr.

    Raises:
        RuntimeError: If ``GATEWAY_KEY`` is missing or empty.
        ValueError: If the timeout or retry environment value cannot be
            converted to a number.
    """
    apiKey = os.environ.get("GATEWAY_KEY")
    if not apiKey:
        raise RuntimeError("GATEWAY_KEY is missing! Set it in setup/.env.")

    return LlmSettings(
        apiKey=apiKey,
        baseUrl=os.environ.get("GATEWAY_URL", DEFAULT_GATEWAY_URL),
        model=os.environ.get("LLM_MODEL", DEFAULT_LLM_MODEL),
        reasoningEffort=os.environ.get(
            "LLM_REASONING_EFFORT",
            DEFAULT_LLM_REASONING_EFFORT,
        ),
        timeoutSeconds=float(
            os.environ.get("LLM_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT_SECONDS))
        ),
        maxRetries=int(os.environ.get("LLM_MAX_RETRIES", str(DEFAULT_MAX_RETRIES))),
    )


def loadEmbeddingSettings() -> EmbeddingSettings:
    """Load embedding settings from the current environment.

    Reads ``EMBEDDING_MODEL``, ``EMBEDDING_BATCH_SIZE`` and
    ``EMBEDDING_DIMENSIONS``, falling back to the module defaults. Numeric
    values are converted to integers but are not checked for positivity here.

    Returns:
        Immutable settings describing the embedding model, batch size, and
        expected vector dimensions.

    Raises:
        ValueError: If a batch-size or dimensions environment value is not a
            valid integer.
    """
    return EmbeddingSettings(
        model=os.environ.get("EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL),
        batchSize=int(
            os.environ.get("EMBEDDING_BATCH_SIZE", str(DEFAULT_EMBEDDING_BATCH_SIZE))
        ),
        dimensions=int(
            os.environ.get(
                "EMBEDDING_DIMENSIONS",
                str(DEFAULT_EMBEDDING_DIMENSIONS),
            )
        ),
    )
