"""Shared OpenAI-compatible client creation and error handling."""

import logging
from collections.abc import Callable
from typing import NoReturn, TypeVar

import openai
from openai import OpenAI

from compliance_search.clients.clients_config import load_openai_client_settings

logger = logging.getLogger(__name__)
ResponseT = TypeVar("ResponseT")


class OpenAIClientError(Exception):
    """Base class for errors raised by the OpenAI-compatible client."""


class OpenAITimeoutError(OpenAIClientError):
    """The OpenAI-compatible API did not respond before the timeout."""


class OpenAIConnectionError(OpenAIClientError):
    """The OpenAI-compatible API could not be reached."""


class OpenAIRateLimitError(OpenAIClientError):
    """The API rate limit was exceeded after retries."""


class OpenAIBudgetExceededError(OpenAIClientError):
    """The API budget has been exhausted."""


class OpenAIConfigError(OpenAIClientError):
    """The API key or selected model is not accepted."""


class OpenAIResponseError(OpenAIClientError):
    """The API returned a response that cannot be used."""


def create_openai_client(
    apiKey: str | None = None,
    baseUrl: str | None = None,
    timeout: float | None = None,
    maxRetries: int | None = None,
) -> OpenAI:
    """Create a gateway client without contacting the API.

    load_openai_client_settings applies overrides, requires a key and validates
    the timeout and retry count.
    """
    settings = load_openai_client_settings(
        apiKey=apiKey,
        baseUrl=baseUrl,
        timeout=timeout,
        maxRetries=maxRetries,
    )
    return OpenAI(
        base_url=settings.baseUrl,
        api_key=settings.apiKey,
        max_retries=settings.maxRetries,
        timeout=settings.timeoutSeconds,
    )


def handle_openai_error(
    exc: openai.APIError,
    *,
    model: str,
    baseUrl: str,
    timeoutSeconds: float | None,
    maxRetries: int,
) -> NoReturn:
    """Translate SDK failures to client exceptions while preserving the original cause.

    The gateway uses HTTP 422 for exhausted budgets. Unknown SDK errors
    propagate unchanged.
    """
    if isinstance(exc, openai.APITimeoutError):
        logger.error(
            "OpenAI request timeout: model=%s timeout=%s retries=%d",
            model, timeoutSeconds, maxRetries,
        )
        timeoutDescription = (
            f" within {timeoutSeconds:.0f} seconds"
            if timeoutSeconds is not None
            else " before timeout"
        )
        raise OpenAITimeoutError(
            f"No response from the OpenAI-compatible API{timeoutDescription}."
        ) from exc
    if isinstance(exc, openai.APIConnectionError):
        logger.error("OpenAI-compatible API unreachable: url=%s error=%s", baseUrl, exc)
        raise OpenAIConnectionError("The OpenAI-compatible API is unreachable.") from exc
    if isinstance(exc, openai.RateLimitError):
        logger.warning(
            "OpenAI rate limit (429) after %d retries: model=%s",
            maxRetries, model,
        )
        raise OpenAIRateLimitError(
            "Too many requests. Try again in a minute."
        ) from exc
    if isinstance(exc, openai.UnprocessableEntityError):
        logger.error("OpenAI-compatible API budget exceeded (422): %s", exc.message)
        raise OpenAIBudgetExceededError(
            "The monthly API budget has been exceeded."
        ) from exc
    if isinstance(exc, (openai.AuthenticationError, openai.PermissionDeniedError)):
        logger.error(
            "OpenAI client configuration error (%d): model=%s message=%s",
            exc.status_code, model, exc.message,
        )
        raise OpenAIConfigError(
            f"API request rejected ({exc.status_code}). Check the API key and model."
        ) from exc
    if isinstance(exc, openai.APIStatusError):
        logger.error(
            "OpenAI-compatible API HTTP error %d: model=%s message=%s",
            exc.status_code, model, exc.message,
        )
        raise OpenAIClientError(
            f"API request failed with HTTP {exc.status_code}."
        ) from exc
    raise exc


def run_openai_request(
    client: OpenAI,
    model: str,
    request: Callable[[], ResponseT],
) -> ResponseT:
    """Run the callable once and translate SDK errors. The SDK handles retries."""
    try:
        return request()
    except openai.APIError as exc:
        timeout = client.timeout
        timeoutSeconds = (
            float(timeout)
            if isinstance(timeout, (int, float))
            else timeout.read
        )
        handle_openai_error(
            exc,
            model=model,
            baseUrl=str(client.base_url),
            timeoutSeconds=timeoutSeconds,
            maxRetries=client.max_retries,
        )
