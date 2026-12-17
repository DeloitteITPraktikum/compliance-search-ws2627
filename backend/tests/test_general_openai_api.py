from unittest.mock import Mock

import openai
import pytest
from openai import OpenAI

from compliance_search import backend_config
from compliance_search.clients.openai.embedding_api import create_embedding
from compliance_search.clients.openai.general_openai_api import (
    OpenAITimeoutError,
    create_openai_client,
    run_openai_request,
)


def test_create_openai_client_uses_gateway_defaults(monkeypatch):
    monkeypatch.setenv("GATEWAY_KEY", "test-key")
    monkeypatch.setenv("GATEWAY_URL", "https://gateway.example.test/v1")

    client = create_openai_client(timeout=12, maxRetries=3)
    try:
        assert str(client.base_url) == f"{backend_config.DEFAULT_GATEWAY_URL}/"
        assert client.timeout == 12
        assert client.max_retries == 3
    finally:
        client.close()


def test_create_openai_client_ignores_environment_timeout(monkeypatch):
    monkeypatch.setenv("GATEWAY_KEY", "test-key")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "45")

    client = create_openai_client()
    try:
        assert client.timeout == backend_config.DEFAULT_LLM_TIMEOUT_SECONDS
    finally:
        client.close()


def test_create_openai_client_uses_default_timeout_when_not_configured(monkeypatch):
    monkeypatch.setenv("GATEWAY_KEY", "test-key")
    monkeypatch.delenv("LLM_TIMEOUT_SECONDS", raising=False)

    client = create_openai_client()
    try:
        assert client.timeout == 60
    finally:
        client.close()


def test_run_openai_request_translates_sdk_timeout(monkeypatch):
    client = OpenAI(
        api_key="test-key",
        base_url="https://gateway.example.test/v1",
        timeout=15,
    )
    monkeypatch.setattr(
        client.embeddings,
        "create",
        Mock(side_effect=openai.APITimeoutError(request=Mock())),
    )
    try:
        with pytest.raises(OpenAITimeoutError):
            run_openai_request(
                client,
                "test-model",
                lambda: client.embeddings.create(model="test-model", input=["test"]),
            )
    finally:
        client.close()


def test_embedding_request_uses_general_openai_error_handling(monkeypatch):
    client = OpenAI(api_key="test-key", timeout=15)
    monkeypatch.setattr(
        client.embeddings,
        "create",
        Mock(side_effect=openai.APITimeoutError(request=Mock())),
    )
    try:
        with pytest.raises(OpenAITimeoutError):
            create_embedding(client, "test")
    finally:
        client.close()
