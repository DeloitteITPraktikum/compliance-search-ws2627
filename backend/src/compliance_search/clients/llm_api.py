"""LLM-Client: sendet einen Prompt an das Modell-Gateway und gibt die Antwort zurück."""
import logging
import time

import openai
from openai import OpenAI

from compliance_search.config import LlmSettings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Eigene Fehlerklassen
# ---------------------------------------------------------------------------
class LlmError(Exception):
    """Basisklasse für alle Fehler des LLM-Clients."""


class LlmTimeoutError(LlmError):
    """Das Gateway hat nicht rechtzeitig geantwortet."""


class LlmConnectionError(LlmError):
    """Das Gateway ist nicht erreichbar (kein Netz, DNS, Verbindungsabbruch)."""


class LlmRateLimitError(LlmError):
    """Zu viele Anfragen (HTTP 429), auch nach den automatischen Wiederholungen."""


class LlmBudgetExceededError(LlmError):
    """Das Monatsbudget ist aufgebraucht (HTTP 422). Nicht wiederholen."""


class LlmConfigError(LlmError):
    """Falscher Key (401) oder nicht erlaubtes Modell (403)."""


class LlmResponseError(LlmError):
    """Das Gateway hat geantwortet, aber die Antwort ist unbrauchbar."""


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------
def startLlmClient(settings: LlmSettings) -> OpenAI:
    """Erstellt einen OpenAI-kompatiblen Client für das Modell-Gateway.

    Args:
        settings: Einstellungen aus ``loadLlmSettings()``.

    Returns:
        Ein konfigurierter ``OpenAI``-Client.
    """
    return OpenAI(
        base_url=settings.baseUrl,
        api_key=settings.apiKey,
        timeout=settings.timeoutSeconds,
        max_retries=settings.maxRetries,
    )


def sendPrompt(
    client: OpenAI,
    settings: LlmSettings,
    prompt: str,
    systemPrompt: str | None = None,
) -> str:
    """Sendet einen Prompt an das LLM und gibt den Antworttext zurück.

    Args:
        client: Client aus ``startLlmClient()``.
        settings: Einstellungen mit Modell und Reasoning Effort.
        prompt: Die eigentliche Anfrage (Rolle "user").
        systemPrompt: Optionale Anweisung, wie das Modell sich verhalten soll.

    Returns:
        Der Antworttext des Modells.

    Raises:
        ValueError: Wenn ``prompt`` leer ist.
        LlmError: Bzw. eine ihrer Unterklassen, wenn die Anfrage scheitert.
    """
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt must be a non-empty string.")

    messages = []
    if systemPrompt:
        messages.append({"role": "system", "content": systemPrompt})
    messages.append({"role": "user", "content": prompt})

    start = time.perf_counter()
    try:
        response = client.chat.completions.create(
            model=settings.model,
            messages=messages,
            reasoning_effort=settings.reasoningEffort,
        )
    # Reihenfolge wichtig: APITimeoutError ist eine Unterklasse von APIConnectionError.
    except openai.APITimeoutError as exc:
        logger.error(
            "LLM timeout: model=%s timeout=%.0fs retries=%d",
            settings.model, settings.timeoutSeconds, settings.maxRetries,
        )
        raise LlmTimeoutError(
            f"No answer from the LLM within {settings.timeoutSeconds:.0f} seconds."
        ) from exc
    except openai.APIConnectionError as exc:
        logger.error("LLM gateway unreachable: url=%s error=%s", settings.baseUrl, exc)
        raise LlmConnectionError("The LLM gateway is unreachable.") from exc
    except openai.RateLimitError as exc:
        logger.warning(
            "LLM rate limit (429) after %d retries: model=%s",
            settings.maxRetries, settings.model,
        )
        raise LlmRateLimitError("Too many LLM requests. Try again in a minute.") from exc
    except openai.UnprocessableEntityError as exc:
        logger.error("LLM budget exceeded (422): %s", exc.message)
        raise LlmBudgetExceededError("The monthly LLM budget has been exceeded.") from exc
    except (openai.AuthenticationError, openai.PermissionDeniedError) as exc:
        logger.error(
            "LLM config error (%d): model=%s message=%s",
            exc.status_code, settings.model, exc.message,
        )
        raise LlmConfigError(
            f"LLM request rejected ({exc.status_code}). Check GATEWAY_KEY and LLM_MODEL."
        ) from exc
    except openai.APIStatusError as exc:
        logger.error(
            "LLM HTTP error %d: model=%s message=%s",
            exc.status_code, settings.model, exc.message,
        )
        raise LlmError(f"LLM request failed with HTTP {exc.status_code}.") from exc

    durationSeconds = time.perf_counter() - start

    # Antwort prüfen: Das Gateway hat geantwortet, aber ist die Antwort brauchbar?
    if not response.choices:
        logger.error("LLM returned no choices: model=%s", settings.model)
        raise LlmResponseError("The LLM returned no answer.")

    content = response.choices[0].message.content
    if not content or not content.strip():
        logger.error(
            "LLM returned empty content: model=%s finish_reason=%s",
            settings.model, response.choices[0].finish_reason,
        )
        raise LlmResponseError("The LLM returned an empty answer.")

    usage = response.usage
    logger.info(
        "LLM answer: model=%s duration=%.1fs tokens_in=%s tokens_out=%s",
        settings.model,
        durationSeconds,
        usage.prompt_tokens if usage else "?",
        usage.completion_tokens if usage else "?",
    )
    return content