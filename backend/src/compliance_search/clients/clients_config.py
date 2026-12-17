"""Settings for the model gateway, document API and Supabase.

Non-secret settings come from backend_config; API credentials come from the environment.
Credentials stay out of object reprs.
"""

import math
import os
from dataclasses import dataclass, field

from compliance_search import backend_config

DEFAULT_DATABASE_API_URL = backend_config.DEFAULT_DATABASE_API_URL
DEFAULT_DOCUMENT_API_URL = backend_config.DEFAULT_DOCUMENT_API_URL
DEFAULT_EMBEDDING_BATCH_SIZE = backend_config.DEFAULT_EMBEDDING_BATCH_SIZE
DEFAULT_EMBEDDING_DIMENSIONS = backend_config.DEFAULT_EMBEDDING_DIMENSIONS
DEFAULT_EMBEDDING_MODEL = backend_config.DEFAULT_EMBEDDING_MODEL
DEFAULT_GATEWAY_URL = backend_config.DEFAULT_GATEWAY_URL
DEFAULT_LLM_MAX_RETRIES = backend_config.DEFAULT_LLM_MAX_RETRIES
DEFAULT_LLM_MODEL = backend_config.DEFAULT_LLM_MODEL
DEFAULT_LLM_REASONING_EFFORT = backend_config.DEFAULT_LLM_REASONING_EFFORT
DEFAULT_LLM_TIMEOUT_SECONDS = backend_config.DEFAULT_LLM_TIMEOUT_SECONDS
DEFAULT_TIMEOUT_SECONDS = backend_config.DEFAULT_LLM_TIMEOUT_SECONDS
DEFAULT_MAX_RETRIES = backend_config.DEFAULT_LLM_MAX_RETRIES


@dataclass(frozen=True)
class OpenAIClientSettings:
    apiKey: str = field(repr=False)
    baseUrl: str
    timeoutSeconds: float
    maxRetries: int


@dataclass(frozen=True)
class LlmSettings:
    apiKey: str = field(repr=False)
    baseUrl: str
    model: str
    reasoningEffort: str
    timeoutSeconds: float
    maxRetries: int


@dataclass(frozen=True)
class EmbeddingSettings:
    model: str
    batchSize: int
    dimensions: int


@dataclass(frozen=True)
class DocumentApiSettings:
    docsUrl: str
    gatewayKey: str | None = field(repr=False)


@dataclass(frozen=True)
class DatabaseApiSettings:
    supabaseUrl: str
    supabaseApiKey: str | None = field(repr=False)


@dataclass(frozen=True)
class AuthSettings:
    jwtSecret: str = field(repr=False)
    tokenExpireMinutes: int
    adminUsername: str | None
    adminPassword: str | None = field(repr=False)


def load_auth_settings() -> AuthSettings:
    """Read the token settings. JWT_SECRET is required; the admin pair is optional."""
    secret = os.getenv("JWT_SECRET")
    if not secret:
        raise RuntimeError("JWT_SECRET is missing! Set it in setup/.env.")
    return AuthSettings(
        jwtSecret=secret,
        tokenExpireMinutes=int(os.getenv("JWT_EXPIRE_MINUTES", backend_config.DEFAULT_TOKEN_EXPIRE_MINUTES)),
        adminUsername=os.getenv("ADMIN_USERNAME") or None,
        adminPassword=os.getenv("ADMIN_PASSWORD") or None,
    )


def load_document_api_settings() -> DocumentApiSettings:
    return DocumentApiSettings(
        docsUrl=backend_config.DEFAULT_DOCUMENT_API_URL,
        gatewayKey=os.getenv("GATEWAY_KEY"),
    )


def load_database_api_settings() -> DatabaseApiSettings:
    return DatabaseApiSettings(
        supabaseUrl=backend_config.DEFAULT_DATABASE_API_URL,
        supabaseApiKey=os.getenv("SUPABASE_API_KEY"),
    )


def load_openai_client_settings(
    apiKey: str | None = None,
    baseUrl: str | None = None,
    timeout: float | None = None,
    maxRetries: int | None = None,
) -> OpenAIClientSettings:
    """Explicit arguments override backend defaults; the API key comes from the environment."""
    key = apiKey or os.getenv("GATEWAY_KEY")
    if not key:
        raise RuntimeError("GATEWAY_KEY is missing! Set it in setup/.env.")

    if timeout is None:
        timeout = backend_config.DEFAULT_LLM_TIMEOUT_SECONDS
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be a finite number greater than zero.")

    if maxRetries is None:
        maxRetries = backend_config.DEFAULT_LLM_MAX_RETRIES
    if maxRetries < 0:
        raise ValueError("maxRetries must not be negative.")

    return OpenAIClientSettings(
        apiKey=key,
        baseUrl=baseUrl or backend_config.DEFAULT_GATEWAY_URL,
        timeoutSeconds=timeout,
        maxRetries=maxRetries,
    )


def load_llm_settings() -> LlmSettings:
    """Chat requests use the same credentials, timeout and retries as the SDK client."""
    client = load_openai_client_settings()
    return LlmSettings(
        apiKey=client.apiKey,
        baseUrl=client.baseUrl,
        model=backend_config.DEFAULT_LLM_MODEL,
        reasoningEffort=backend_config.DEFAULT_LLM_REASONING_EFFORT,
        timeoutSeconds=client.timeoutSeconds,
        maxRetries=client.maxRetries,
    )


def load_embedding_settings() -> EmbeddingSettings:
    batchSize = backend_config.DEFAULT_EMBEDDING_BATCH_SIZE
    if batchSize < 1:
        raise ValueError("DEFAULT_EMBEDDING_BATCH_SIZE must be greater than zero.")

    return EmbeddingSettings(
        model=backend_config.DEFAULT_EMBEDDING_MODEL,
        batchSize=batchSize,
        dimensions=backend_config.DEFAULT_EMBEDDING_DIMENSIONS,
    )
