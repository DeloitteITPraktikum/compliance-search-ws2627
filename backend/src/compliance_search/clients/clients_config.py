"""Settings for the model gateway, document API and Supabase.

Loaders read the environment at call time. Credentials stay out of object reprs.
"""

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
DEFAULT_TOKEN_EXPIRE_MINUTES = 480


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
        tokenExpireMinutes=int(os.getenv("JWT_EXPIRE_MINUTES", DEFAULT_TOKEN_EXPIRE_MINUTES)),
        adminUsername=os.getenv("ADMIN_USERNAME") or None,
        adminPassword=os.getenv("ADMIN_PASSWORD") or None,
    )


def load_document_api_settings() -> DocumentApiSettings:
    return DocumentApiSettings(
        docsUrl=os.getenv("DOCS_URL", DEFAULT_DOCUMENT_API_URL),
        gatewayKey=os.getenv("GATEWAY_KEY"),
    )


def load_database_api_settings() -> DatabaseApiSettings:
    return DatabaseApiSettings(
        supabaseUrl=os.getenv("SUPABASE_URL", DEFAULT_DATABASE_API_URL),
        supabaseApiKey=os.getenv("SUPABASE_API_KEY"),
    )


def load_openai_client_settings(
    apiKey: str | None = None,
    baseUrl: str | None = None,
    timeout: float | None = None,
    maxRetries: int | None = None,
) -> OpenAIClientSettings:
    """Explicit overrides take precedence. Empty keys and URLs fall back to the environment."""
    key = apiKey or os.getenv("GATEWAY_KEY")
    if not key:
        raise RuntimeError("GATEWAY_KEY is missing! Set it in setup/.env.")

    if timeout is None:
        timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS))
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be a finite number greater than zero.")

    if maxRetries is None:
        maxRetries = int(os.getenv("LLM_MAX_RETRIES", DEFAULT_MAX_RETRIES))
    if maxRetries < 0:
        raise ValueError("maxRetries must not be negative.")

    return OpenAIClientSettings(
        apiKey=key,
        baseUrl=baseUrl or os.getenv("GATEWAY_URL", DEFAULT_GATEWAY_URL),
        timeoutSeconds=timeout,
        maxRetries=maxRetries,
    )


def load_llm_settings() -> LlmSettings:
    """Chat requests use the same credentials, timeout and retries as the SDK client."""
    client = load_openai_client_settings()
    return LlmSettings(
        apiKey=client.apiKey,
        baseUrl=client.baseUrl,
        model=os.getenv("LLM_MODEL", DEFAULT_LLM_MODEL),
        reasoningEffort=os.getenv("LLM_REASONING_EFFORT", DEFAULT_LLM_REASONING_EFFORT),
        timeoutSeconds=client.timeoutSeconds,
        maxRetries=client.maxRetries,
    )


def load_embedding_settings() -> EmbeddingSettings:
    batchSize = int(os.getenv("EMBEDDING_BATCH_SIZE", DEFAULT_EMBEDDING_BATCH_SIZE))
    if batchSize < 1:
        raise ValueError("EMBEDDING_BATCH_SIZE must be greater than zero.")

    return EmbeddingSettings(
        model=os.getenv("EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL),
        batchSize=batchSize,
        dimensions=int(os.getenv("EMBEDDING_DIMENSIONS", DEFAULT_EMBEDDING_DIMENSIONS)),
    )
