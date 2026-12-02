"""Shared OpenAI-compatible client creation and error handling."""

import logging
from collections.abc import Callable
from typing import NoReturn, TypeVar

import openai
from openai import OpenAI

from compliance_search.clients.clients_config import loadOpenAIClientSettings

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


def createOpenAIClient(
    apiKey: str | None = None,
    baseUrl: str | None = None,
    timeout: float | None = None,
    maxRetries: int | None = None,
) -> OpenAI:
    """Create an OpenAI SDK client configured for the model gateway.

    Explicit values override their corresponding environment-backed settings.
    The returned client is configured with the resolved base URL, API key,
    timeout and retry count. This function does not make a network request.

    Args:
        apiKey: Optional credential override; if omitted, the configured
            ``GATEWAY_KEY`` is used.
        baseUrl: Optional gateway URL override.
        timeout: Optional positive timeout override in seconds.
        maxRetries: Optional non-negative retry-count override.

    Returns:
        A configured :class:`openai.OpenAI` client.

    Raises:
        RuntimeError: If no gateway API key is configured.
        ValueError: If the timeout is invalid, the retry count is negative, or
            a numeric environment setting cannot be parsed.
    """
    settings = loadOpenAIClientSettings(
        apiKey=apiKey,
        baseUrl=baseUrl,
        timeout=timeout,
        maxRetries=maxRetries,
    )
    clientOptions = {
        "base_url": settings.baseUrl,
        "api_key": settings.apiKey,
        "max_retries": settings.maxRetries,
        "timeout": settings.timeoutSeconds,
    }
    return OpenAI(**clientOptions)


def handleOpenAIError(
    exc: openai.APIError,
    *,
    model: str,
    baseUrl: str,
    timeoutSeconds: float | None,
    maxRetries: int,
) -> NoReturn:
    """Translate known SDK errors into stable client-level exceptions.

    Timeout, connection, rate-limit, budget, authentication/permission and
    other HTTP status failures are mapped to the corresponding exceptions in
    this module. The original SDK exception is retained as ``__cause__``.
    Unrecognized :class:`openai.APIError` instances are re-raised unchanged.

    Args:
        exc: API error raised by the OpenAI SDK.
        model: Model identifier associated with the failed request, used in
            diagnostic logging.
        baseUrl: Gateway URL associated with the client, used in connection
            error logging.
        timeoutSeconds: Configured request timeout, if available.
        maxRetries: Configured SDK retry count, used in diagnostic logging.

    Raises:
        OpenAITimeoutError: If the SDK reports a request timeout.
        OpenAIConnectionError: If the gateway cannot be reached.
        OpenAIRateLimitError: If the SDK reports a rate-limit failure.
        OpenAIBudgetExceededError: If the gateway reports a 422 response.
        OpenAIConfigError: If authentication or permissions are rejected.
        OpenAIClientError: For other HTTP status errors.
        openai.APIError: The original error when it does not match a handled
            SDK error subtype.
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


def runOpenAIRequest(
    client: OpenAI,
    model: str,
    request: Callable[[], ResponseT],
) -> ResponseT:
    """Execute a deferred SDK request and normalize its API errors.

    The callable is invoked once; retry behavior belongs to the configured
    OpenAI client. If the SDK raises an :class:`openai.APIError`, its details
    and the client's timeout, base URL and retry count are passed to
    :func:`handleOpenAIError`.

    Args:
        client: Configured SDK client whose settings provide error context.
        model: Model identifier associated with the request.
        request: Zero-argument callable that performs the SDK operation.

    Returns:
        The value returned by ``request``, preserving its type.

    Raises:
        OpenAIClientError: If a recognized SDK failure is translated to a
            client-level exception.
        openai.APIError: If an unrecognized SDK API error is re-raised.
        Exception: Any non-OpenAI exception raised by ``request`` propagates
            unchanged.
    """
    try:
        return request()
    except openai.APIError as exc:
        timeout = client.timeout
        timeoutSeconds = (
            float(timeout)
            if isinstance(timeout, (int, float))
            else timeout.read
        )
        handleOpenAIError(
            exc,
            model=model,
            baseUrl=str(client.base_url),
            timeoutSeconds=timeoutSeconds,
            maxRetries=client.max_retries,
        )