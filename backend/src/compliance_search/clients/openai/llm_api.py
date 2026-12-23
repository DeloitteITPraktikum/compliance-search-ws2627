"""LLM-Client: sends prompts to the model gateway and returns the response."""

import logging
import time

from openai import OpenAI

from compliance_search.clients.openai.general_openai_api import (
    OpenAIResponseError,
    run_openai_request,
)
from compliance_search.clients.clients_config import LlmSettings

logger = logging.getLogger(__name__)


def send_messages(
    client: OpenAI,
    settings: LlmSettings,
    messages: list[dict[str, str]],
    response_format: dict | None = None,
) -> str:
    """Send prepared messages and return the first answer.

    Reject empty requests and raise OpenAIResponseError for missing or blank answers.
    """
    if not messages:
        raise ValueError("messages must not be empty.")
    
    extra = {"response_format": response_format} if response_format else {}
    start = time.perf_counter()
    response = run_openai_request(
        client,
        settings.model,
        lambda: client.chat.completions.create(
            model=settings.model,
            messages=messages,
            reasoning_effort=settings.reasoningEffort,
            **extra,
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
