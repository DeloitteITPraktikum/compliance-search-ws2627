"""Zentrale Konfiguration für den LLM-Client. Alle Werte kommen aus Umgebungsvariablen."""
import os
from dataclasses import dataclass, field

# Standardwerte: werden genutzt, wenn die Umgebungsvariable nicht gesetzt ist.
DEFAULT_GATEWAY_URL = "https://tud-llm.pgoell.com/v1"
DEFAULT_MODEL = "gpt-6-luna"
DEFAULT_REASONING_EFFORT = "low"
DEFAULT_TIMEOUT_SECONDS = 60.0
DEFAULT_MAX_RETRIES = 2


@dataclass(frozen=True)
class LlmSettings:
    """Alle Einstellungen, die der LLM-Client braucht."""

    apiKey: str = field(repr=False)  # repr=False: der Key erscheint nie in Logs oder print()
    baseUrl: str
    model: str
    reasoningEffort: str
    timeoutSeconds: float
    maxRetries: int


def loadLlmSettings() -> LlmSettings:
    """Liest die LLM-Einstellungen aus den Umgebungsvariablen.

    Raises:
        RuntimeError: Wenn GATEWAY_KEY fehlt.
    """
    apiKey = os.environ.get("GATEWAY_KEY")
    if not apiKey:
        raise RuntimeError("GATEWAY_KEY is missing! Set it in setup/.env.")

    return LlmSettings(
        apiKey=apiKey,
        baseUrl=os.environ.get("GATEWAY_URL", DEFAULT_GATEWAY_URL),
        model=os.environ.get("LLM_MODEL", DEFAULT_MODEL),
        reasoningEffort=os.environ.get("LLM_REASONING_EFFORT", DEFAULT_REASONING_EFFORT),
        timeoutSeconds=float(os.environ.get("LLM_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS)),
        maxRetries=int(os.environ.get("LLM_MAX_RETRIES", DEFAULT_MAX_RETRIES)),
    )