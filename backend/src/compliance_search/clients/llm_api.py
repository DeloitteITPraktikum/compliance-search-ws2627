"""LLM-Client: sends prompts to the model gateway and returns the response."""

import logging
import time

from openai import OpenAI

from compliance_search.clients.general_openai_api import (
    OpenAIClientError,
    OpenAIResponseError,
    runOpenAIRequest,
)
from compliance_search.clients.clients_config import LlmSettings

logger = logging.getLogger(__name__)


def sendPrompt(
    client: OpenAI,
    settings: LlmSettings,
    prompt: str,
    systemPrompt: str | None = None,
) -> str:
    """Send a prompt to the LLM and return its answer.

    Args:
        client: Client created by ``createOpenAIClient()``.
        settings: Settings containing the model and reasoning effort.
        prompt: The user request.
        systemPrompt: Optional system instruction.

    Returns:
        The model's answer text.

    Raises:
        ValueError: If ``prompt`` is empty.
        OpenAIClientError: If the API request fails or returns no usable answer.
    """
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt must be a non-empty string.")

    messages = []
    if systemPrompt:
        messages.append({"role": "system", "content": systemPrompt})
    messages.append({"role": "user", "content": prompt})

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
