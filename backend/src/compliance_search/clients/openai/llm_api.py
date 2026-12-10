"""LLM-Client: sends prompts to the model gateway and returns the response."""

import logging
import time

from openai import OpenAI

from compliance_search.clients.openai.general_openai_api import (
    OpenAIClientError,
    OpenAIResponseError,
    runOpenAIRequest,
)
from compliance_search.clients.clients_config import LlmSettings

logger = logging.getLogger(__name__)


def sendMessages(
    client: OpenAI,
    settings: LlmSettings,
    messages: list[dict[str, str]],
) -> str:
    """Send a chat request and return the first choice's text content.

    The model and reasoning effort come from ``settings``; the supplied client performs
    the network request. Duration and token usage are logged after a usable
    response is received.

    Args:
        client: Configured OpenAI-compatible client, typically created by
            :func:`createOpenAIClient`.
        settings: Chat settings supplying the model and reasoning effort.
        messages: Chat messages, typically built by
            :func:`compliance_search.query.retrieval.prompt_builder.buildMessages`.
    
    Returns:
        Non-empty text content from the first completion choice.

    Raises:
        ValueError: If ``messages`` is empty.
        OpenAIClientError: If the request fails or the response contains no
            choices or no non-empty text in the first choice.
    """
    if not messages:
        raise ValueError("messages must not be empty.")

    start = time.perf_counter()
    response = runOpenAIRequest(
        client,
        settings.model,
        lambda: client.chat.completions.create(
            model=settings.model,
            messages=messages,
            reasoning_effort=settings.reasoningEffort,
        ),
    )

    durationSeconds = time.perf_counter() - start
    if not response.choices:
        logger.error("OpenAI API returned no choices: model=%s", settings.model)
        raise OpenAIResponseError("The API returned no answer.")

    choice = response.choices[0]
    content = choice.message.content
    if not content or not content.strip():
        logger.error(
            "OpenAI API returned empty content: model=%s finish_reason=%s",
            settings.model, choice.finish_reason,
        )
        raise OpenAIResponseError("The API returned an empty answer.")

    usage = response.usage
    logger.info(
        "LLM answer: model=%s duration=%.1fs tokens_in=%s tokens_out=%s",
        settings.model,
        durationSeconds,
        usage.prompt_tokens if usage else "?",
        usage.completion_tokens if usage else "?",
    )
    return content
