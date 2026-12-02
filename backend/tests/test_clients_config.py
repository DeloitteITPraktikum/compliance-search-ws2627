from unittest.mock import Mock

import pytest

from compliance_search.clients.embedding_api import createEmbeddings
from compliance_search.clients.clients_config import (
    DEFAULT_EMBEDDING_BATCH_SIZE,
    DEFAULT_EMBEDDING_DIMENSIONS,
    DEFAULT_EMBEDDING_MODEL,
    loadEmbeddingSettings,
    loadLlmSettings,
    loadOpenAIClientSettings,
)


def test_load_llm_settings_reads_environment(monkeypatch):
    monkeypatch.setenv("GATEWAY_KEY", "test-key")
    monkeypatch.setenv("GATEWAY_URL", "https://gateway.example.test/v1")
    monkeypatch.setenv("LLM_MODEL", "custom-chat-model")
    monkeypatch.setenv("LLM_REASONING_EFFORT", "medium")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "30")
    monkeypatch.setenv("LLM_MAX_RETRIES", "4")

    settings = loadLlmSettings()

    assert settings.apiKey == "test-key"
    assert settings.baseUrl == "https://gateway.example.test/v1"
    assert settings.model == "custom-chat-model"
    assert settings.reasoningEffort == "medium"
    assert settings.timeoutSeconds == 30
    assert settings.maxRetries == 4
    assert "test-key" not in repr(settings)


def test_load_embedding_settings_uses_defaults(monkeypatch):
    monkeypatch.delenv("EMBEDDING_MODEL", raising=False)
    monkeypatch.delenv("EMBEDDING_BATCH_SIZE", raising=False)
    monkeypatch.delenv("EMBEDDING_DIMENSIONS", raising=False)

    settings = loadEmbeddingSettings()

    assert settings.model == DEFAULT_EMBEDDING_MODEL
    assert settings.batchSize == DEFAULT_EMBEDDING_BATCH_SIZE
    assert settings.dimensions == DEFAULT_EMBEDDING_DIMENSIONS


def test_load_embedding_settings_reads_environment(monkeypatch):
    monkeypatch.setenv("EMBEDDING_MODEL", "custom-embedding-model")
    monkeypatch.setenv("EMBEDDING_BATCH_SIZE", "50")
    monkeypatch.setenv("EMBEDDING_DIMENSIONS", "768")

    settings = loadEmbeddingSettings()

    assert settings.model == "custom-embedding-model"
    assert settings.batchSize == 50
    assert settings.dimensions == 768


def test_create_embeddings_uses_configured_model_dimensions_and_batch_size(
    monkeypatch,
):
    monkeypatch.setenv("EMBEDDING_MODEL", "custom-embedding-model")
    monkeypatch.setenv("EMBEDDING_BATCH_SIZE", "1")
    monkeypatch.setenv("EMBEDDING_DIMENSIONS", "3")
    client = Mock()
    client.embeddings.create.side_effect = [
        Mock(data=[Mock(index=0, embedding=[1.0, 2.0, 3.0])]),
        Mock(data=[Mock(index=0, embedding=[4.0, 5.0, 6.0])]),
    ]

    vectors = createEmbeddings(client, ["first", "second"])

    assert vectors == [[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]]
    assert [
        call.kwargs for call in client.embeddings.create.call_args_list
    ] == [
        {"model": "custom-embedding-model", "input": ["first"]},
        {"model": "custom-embedding-model", "input": ["second"]},
    ]


def test_create_embeddings_restores_input_order_from_response_indexes(monkeypatch):
    monkeypatch.setenv("EMBEDDING_DIMENSIONS", "2")
    client = Mock()
    client.embeddings.create.return_value = Mock(
        data=[
            Mock(index=1, embedding=[3.0, 4.0]),
            Mock(index=0, embedding=[1.0, 2.0]),
        ]
    )

    vectors = createEmbeddings(client, ["first", "second"])

    assert vectors == [[1.0, 2.0], [3.0, 4.0]]


@pytest.mark.parametrize(
    "indexes",
    [
        [0, 0],
        [0, 2],
        [0, None],
    ],
)
def test_create_embeddings_rejects_invalid_response_indexes(monkeypatch, indexes):
    monkeypatch.setenv("EMBEDDING_DIMENSIONS", "1")
    client = Mock()
    client.embeddings.create.return_value = Mock(
        data=[
            Mock(index=indexes[0], embedding=[1.0]),
            Mock(index=indexes[1], embedding=[2.0]),
        ]
    )

    with pytest.raises(RuntimeError, match="indexes"):
        createEmbeddings(client, ["first", "second"])


def test_load_openai_client_settings_applies_overrides(monkeypatch):
    monkeypatch.setenv("GATEWAY_KEY", "test-key")
    monkeypatch.setenv("GATEWAY_URL", "https://gateway.example.test/v1")

    settings = loadOpenAIClientSettings(
        baseUrl="https://override.example.test/v1",
        timeout=12,
        maxRetries=3,
    )

    assert settings.apiKey == "test-key"
    assert settings.baseUrl == "https://override.example.test/v1"
    assert settings.timeoutSeconds == 12
    assert settings.maxRetries == 3


@pytest.mark.parametrize("timeout", [0, -1, float("inf"), float("nan")])
def test_load_openai_client_settings_rejects_invalid_timeout(monkeypatch, timeout):
    monkeypatch.setenv("GATEWAY_KEY", "test-key")

    with pytest.raises(ValueError, match="timeout"):
        loadOpenAIClientSettings(timeout=timeout)


def test_load_openai_client_settings_requires_api_key(monkeypatch):
    monkeypatch.delenv("GATEWAY_KEY", raising=False)

    with pytest.raises(RuntimeError, match="GATEWAY_KEY"):
        loadOpenAIClientSettings()
