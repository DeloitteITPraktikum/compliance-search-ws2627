"""General HTTP helpers shared by API clients."""

from collections import deque
from collections.abc import Mapping
import logging
from threading import Lock
import time
from typing import Any
from urllib.parse import urlsplit

import requests

MAX_REQUESTS_PER_MINUTE = 60

logger = logging.getLogger(__name__)
requestTimes: dict[str, deque[float]] = {}
requestLock = Lock()


class RestApiError(Exception):
    """Base class for errors raised by REST API clients."""


class RestApiTimeoutError(requests.Timeout, RestApiError):
    """The REST API did not respond before the request timeout."""


class RestApiConnectionError(requests.ConnectionError, RestApiError):
    """The REST API could not be reached."""


class RestApiRequestError(requests.RequestException, RestApiError):
    """The REST request failed before receiving an HTTP response."""


class RestApiHTTPError(requests.HTTPError, RestApiError):
    """The REST API returned an unsuccessful HTTP status."""


class RestApiRateLimitError(RestApiHTTPError):
    """The REST API rate limit remained exceeded after retries."""


class RestApiConfigError(RestApiHTTPError):
    """The REST API rejected the request credentials or permissions."""


class RestApiServerError(RestApiHTTPError):
    """The REST API returned a server error."""


def sendApiRequest(
    session: requests.Session,
    method: str,
    url: str,
    *,
    params: dict[str, str] | None = None,
    jsonData: Mapping[str, Any] | list[Mapping[str, Any]] | list[str] | None = None,
    data: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 60,
) -> requests.Response:
    """Send an HTTP request with per-host rate limiting and normalized errors.

    The rate limiter permits at most ``MAX_REQUESTS_PER_MINUTE`` attempts per
    URL host and port in a rolling 60-second window within this
    Python process. Its lock protects slot reservation only; it is released
    before sleeping or performing network I/O. HTTP 429 responses are retried
    up to five times, honoring a numeric ``Retry-After`` value when supplied
    and otherwise using exponential backoff. GET and HEAD also retry
    transient connection errors and timeouts (at most five total attempts).

    Mapping-valued ``jsonData`` is copied to a regular dictionary before being
    passed to ``requests``; supported list values are passed through as-is.

    Args:
        session: Requests session used to make the HTTP call, including its
            configured default headers and authentication.
        method: HTTP method, such as ``"GET"`` or ``"POST"``.
        url: Absolute endpoint URL; its origin selects the rate-limit bucket.
        params: Optional query parameters.
        jsonData: Optional JSON-compatible mapping or supported list payload.
        data: Optional raw request body.
        headers: Optional headers for this request, in addition to session
            defaults.
        timeout: Per-request timeout in seconds.

    Returns:
        The successful :class:`requests.Response`.

    Raises:
        RestApiTimeoutError: If the request times out.
        RestApiConnectionError: If the API host cannot be reached.
        RestApiRequestError: If another request-level error occurs before an
            HTTP response is received.
        RestApiConfigError: If credentials or permissions are rejected.
        RestApiRateLimitError: If the rate limit persists after retries.
        RestApiServerError: If the API returns a server error.
        RestApiHTTPError: If the API returns another unsuccessful status.
    """
    host = urlsplit(url).netloc.casefold()
    for attempt in range(5):
        while True:
            with requestLock:
                now = time.monotonic()
                times = requestTimes.setdefault(host, deque())
                while times and now - times[0] >= 60:
                    times.popleft()

                if len(times) < MAX_REQUESTS_PER_MINUTE:
                    times.append(now)
                    break

                waitSeconds = 60 - (now - times[0]) + 0.1

            time.sleep(waitSeconds)

        try:
            response = session.request(
                method,
                url,
                params=params,
                json=dict(jsonData) if isinstance(jsonData, Mapping) else jsonData,
                data=data,
                headers=headers,
                timeout=timeout,
            )
        except requests.Timeout as exc:
            if method.upper() in {"GET", "HEAD"} and attempt < 4:
                logger.warning("REST read timed out; retrying (attempt %d/5)", attempt + 1)
                time.sleep(2 ** attempt)
                continue
            logger.error("REST API request timed out: method=%s timeout=%s", method, timeout)
            raise RestApiTimeoutError(
                f"No response from the REST API within {timeout} seconds."
            ) from exc
        except requests.ConnectionError as exc:
            if (
                method.upper() in {"GET", "HEAD"}
                and not isinstance(exc, requests.exceptions.SSLError)
                and attempt < 4
            ):
                logger.warning("REST read connection failed; retrying (attempt %d/5)", attempt + 1)
                time.sleep(2 ** attempt)
                continue
            logger.error("REST API is unreachable: method=%s", method)
            raise RestApiConnectionError("The REST API is unreachable.") from exc
        except requests.RequestException as exc:
            logger.error("REST API request failed: method=%s error=%s", method, exc)
            raise RestApiRequestError("The REST API request failed.") from exc

        if response.status_code != 429:
            try:
                response.raise_for_status()
            except requests.HTTPError as exc:
                statusCode = response.status_code
                message = f"REST API request failed with HTTP {statusCode}."
                if statusCode in (401, 403):
                    logger.error("REST API configuration error (HTTP %d).", statusCode)
                    raise RestApiConfigError(message, response=response) from exc
                if statusCode >= 500:
                    logger.error("REST API server error (HTTP %d).", statusCode)
                    raise RestApiServerError(message, response=response) from exc
                logger.error("REST API request error (HTTP %d).", statusCode)
                raise RestApiHTTPError(message, response=response) from exc
            return response

        retryAfter = response.headers.get("Retry-After")
        try:
            waitSeconds = float(retryAfter) if retryAfter else 2 ** attempt
        except (TypeError, ValueError):
            waitSeconds = 2 ** attempt
        time.sleep(max(waitSeconds, 0.1))

    error = requests.HTTPError(
        "API request limit persisted after five retries.",
        response=response,
    )
    logger.warning("REST API rate limit persisted after five retries.")
    raise RestApiRateLimitError(
        "Too many requests. Try again in a minute.",
        response=response,
    ) from error


def startSession(
    apiKey: str,
    *,
    headers: dict[str, str] | None = None,
) -> requests.Session:
    """Create a reusable HTTP session with API authentication headers.

    Caller-supplied headers are added first. The session's Authorization
    header is then set from ``apiKey``; ``Content-Type`` defaults to JSON but
    can be overridden through ``headers``.

    Args:
        apiKey: Non-empty API credential used for Authorization.
        headers: Optional additional default headers, for example Supabase's
            ``apikey`` header.

    Returns:
        A configured :class:`requests.Session`. The caller owns its lifecycle
        and should close it when no longer needed.

    Raises:
        RuntimeError: If ``apiKey`` is empty.
    """
    if not apiKey:
        raise RuntimeError("API key is missing.")

    session = requests.Session()
    session.headers.update(headers or {})
    session.headers["Authorization"] = f"Bearer {apiKey}"
    session.headers.setdefault("Content-Type", "application/json")
    return session
