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
    """Settings used to construct an OpenAI-compatible SDK client."""

    apiKey: str = field(repr=False)
    baseUrl: str
    timeoutSeconds: float
    maxRetries: int


@dataclass(frozen=True)
class LlmSettings:
    """Settings for chat completion requests."""

    apiKey: str = field(repr=False)
    baseUrl: str
    model: str
    reasoningEffort: str
    timeoutSeconds: float
    maxRetries: int


@dataclass(frozen=True)
class EmbeddingSettings:
    """Settings for embedding requests."""

    model: str
    batchSize: int
    dimensions: int


@dataclass(frozen=True)
class DocumentApiSettings:
    """Configuration for the document API."""

    docsUrl: str
    gatewayKey: str | None = field(repr=False)


@dataclass(frozen=True)
class DatabaseApiSettings:
    """Configuration for the Supabase database and storage API."""

    supabaseUrl: str
    supabaseApiKey: str | None = field(repr=False)


def loadDocumentApiSettings() -> DocumentApiSettings:
    """Load document API URL and its gateway key from the environment."""
    return DocumentApiSettings(
        docsUrl=os.environ.get("DOCS_URL", DEFAULT_DOCUMENT_API_URL),
        gatewayKey=os.environ.get("GATEWAY_KEY"),
    )


def loadDatabaseApiSettings() -> DatabaseApiSettings:
    """Load database API URL and its required API key from the environment."""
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
    """Load SDK client settings, applying explicit overrides over environment defaults."""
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
    """Load chat completion settings from the environment."""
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
    """Load embedding model, batch size, and vector dimensions from the environment."""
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
