from unittest.mock import Mock

import pytest

from compliance_search import backend_config
from compliance_search.clients.openai.embedding_api import create_embedding, create_embeddings
from compliance_search.clients.clients_config import (
    DEFAULT_EMBEDDING_BATCH_SIZE,
    DEFAULT_EMBEDDING_DIMENSIONS,
    DEFAULT_EMBEDDING_MODEL,
    DEFAULT_DATABASE_API_URL,
    DEFAULT_DOCUMENT_API_URL,
    DEFAULT_GATEWAY_URL,
    DEFAULT_LLM_MODEL,
    DEFAULT_LLM_REASONING_EFFORT,
    DEFAULT_MAX_RETRIES,
    DEFAULT_TIMEOUT_SECONDS,
    load_database_api_settings,
    load_document_api_settings,
    load_embedding_settings,
    load_llm_settings,
    load_openai_client_settings,
)


def test_load_document_api_settings_uses_default_url_and_reads_key(monkeypatch):
    monkeypatch.delenv("DOCS_URL", raising=False)
    monkeypatch.setenv("GATEWAY_KEY", "gateway-secret")
    settings = load_document_api_settings()

    assert settings.docsUrl == DEFAULT_DOCUMENT_API_URL
    assert settings.gatewayKey == "gateway-secret"
    assert "gateway-secret" not in repr(settings)


def test_load_document_api_settings_ignores_url_environment(monkeypatch):
    monkeypatch.setenv("DOCS_URL", "https://documents.example.test")
    settings = load_document_api_settings()

    assert settings.docsUrl == DEFAULT_DOCUMENT_API_URL


def test_load_database_api_settings_uses_default_url_and_reads_key(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.setenv("SUPABASE_API_KEY", "database-secret")

    settings = load_database_api_settings()

    assert settings.supabaseUrl == DEFAULT_DATABASE_API_URL
    assert settings.supabaseApiKey == "database-secret"
    assert "database-secret" not in repr(settings)


def test_load_database_api_settings_ignores_url_environment(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://database.example.test")
    monkeypatch.delenv("SUPABASE_API_KEY", raising=False)

    settings = load_database_api_settings()

    assert settings.supabaseUrl == DEFAULT_DATABASE_API_URL
    assert settings.supabaseApiKey is None


def test_load_database_api_settings_uses_default_url_without_api_key(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_API_KEY", raising=False)

    settings = load_database_api_settings()

    assert settings.supabaseUrl == DEFAULT_DATABASE_API_URL
    assert settings.supabaseApiKey is None


def test_load_llm_settings_uses_backend_defaults_and_environment_key(monkeypatch):
    monkeypatch.setenv("GATEWAY_KEY", "test-key")
    monkeypatch.setenv("GATEWAY_URL", "https://gateway.example.test/v1")
    monkeypatch.setenv("LLM_MODEL", "custom-chat-model")
    monkeypatch.setenv("LLM_REASONING_EFFORT", "medium")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "30")
    monkeypatch.setenv("LLM_MAX_RETRIES", "4")

    settings = load_llm_settings()

    assert settings.apiKey == "test-key"
    assert settings.baseUrl == DEFAULT_GATEWAY_URL
    assert settings.model == DEFAULT_LLM_MODEL
    assert settings.reasoningEffort == DEFAULT_LLM_REASONING_EFFORT
    assert settings.timeoutSeconds == DEFAULT_TIMEOUT_SECONDS
    assert settings.maxRetries == DEFAULT_MAX_RETRIES
    assert "test-key" not in repr(settings)


def test_load_embedding_settings_uses_defaults(monkeypatch):
    monkeypatch.delenv("EMBEDDING_MODEL", raising=False)
    monkeypatch.delenv("EMBEDDING_BATCH_SIZE", raising=False)
    monkeypatch.delenv("EMBEDDING_DIMENSIONS", raising=False)

    settings = load_embedding_settings()

    assert settings.model == DEFAULT_EMBEDDING_MODEL
    assert settings.batchSize == DEFAULT_EMBEDDING_BATCH_SIZE
    assert settings.dimensions == DEFAULT_EMBEDDING_DIMENSIONS


@pytest.mark.parametrize("size", ["0", "-1"])
def test_embedding_batch_size_ignores_environment(monkeypatch, size):
    monkeypatch.setenv("EMBEDDING_BATCH_SIZE", size)
    assert load_embedding_settings().batchSize == DEFAULT_EMBEDDING_BATCH_SIZE


def test_embedding_batch_size_config_must_be_positive(monkeypatch):
    monkeypatch.setattr(backend_config, "DEFAULT_EMBEDDING_BATCH_SIZE", 0)
    with pytest.raises(ValueError, match="DEFAULT_EMBEDDING_BATCH_SIZE"):
        load_embedding_settings()


def test_load_embedding_settings_ignores_environment(monkeypatch):
    monkeypatch.setenv("EMBEDDING_MODEL", "custom-embedding-model")
    monkeypatch.setenv("EMBEDDING_BATCH_SIZE", "50")
    monkeypatch.setenv("EMBEDDING_DIMENSIONS", "768")

    settings = load_embedding_settings()

    assert settings.model == DEFAULT_EMBEDDING_MODEL
    assert settings.batchSize == DEFAULT_EMBEDDING_BATCH_SIZE
    assert settings.dimensions == DEFAULT_EMBEDDING_DIMENSIONS


def test_single_embedding_matches_one_item_batch(monkeypatch):
    monkeypatch.setattr(backend_config, "DEFAULT_EMBEDDING_MODEL", "test-model")
    monkeypatch.setattr(backend_config, "DEFAULT_EMBEDDING_DIMENSIONS", 2)
    client = Mock()
    client.embeddings.create.return_value = Mock(data=[Mock(index=0, embedding=[1.0, 2.0])])

    assert create_embedding(client, "question") == [1.0, 2.0]
    client.embeddings.create.assert_called_once_with(model="test-model", input=["question"])
    assert create_embeddings(client, ["question"]) == [[1.0, 2.0]]


@pytest.mark.parametrize("text, error", [(None, TypeError), ("  ", ValueError)])
def test_single_embedding_rejects_invalid_input_before_request(text, error):
    client = Mock()
    with pytest.raises(error):
        create_embedding(client, text)
    client.embeddings.create.assert_not_called()


@pytest.mark.parametrize("embed, texts", [(create_embedding, "one"), (create_embeddings, ["one"])])
def test_embedding_rejects_wrong_vector_size(monkeypatch, embed, texts):
    monkeypatch.setattr(backend_config, "DEFAULT_EMBEDDING_DIMENSIONS", 2)
    client = Mock()
    client.embeddings.create.return_value = Mock(data=[Mock(index=0, embedding=[1.0])])
    with pytest.raises(RuntimeError, match="Expected 2 embedding dimensions"):
        embed(client, texts)


def test_create_embeddings_uses_configured_model_dimensions_and_batch_size(
    monkeypatch,
):
    monkeypatch.setattr(backend_config, "DEFAULT_EMBEDDING_MODEL", "custom-embedding-model")
    monkeypatch.setattr(backend_config, "DEFAULT_EMBEDDING_BATCH_SIZE", 1)
    monkeypatch.setattr(backend_config, "DEFAULT_EMBEDDING_DIMENSIONS", 3)
    client = Mock()
    client.embeddings.create.side_effect = [
        Mock(data=[Mock(index=0, embedding=[1.0, 2.0, 3.0])]),
        Mock(data=[Mock(index=0, embedding=[4.0, 5.0, 6.0])]),
    ]

    vectors = create_embeddings(client, ["first", "second"])

    assert vectors == [[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]]
    assert [
        call.kwargs for call in client.embeddings.create.call_args_list
    ] == [
        {"model": "custom-embedding-model", "input": ["first"]},
        {"model": "custom-embedding-model", "input": ["second"]},
    ]


def test_create_embeddings_restores_input_order_from_response_indexes(monkeypatch):
    monkeypatch.setattr(backend_config, "DEFAULT_EMBEDDING_DIMENSIONS", 2)
    client = Mock()
    client.embeddings.create.return_value = Mock(
        data=[
            Mock(index=1, embedding=[3.0, 4.0]),
            Mock(index=0, embedding=[1.0, 2.0]),
        ]
    )

    vectors = create_embeddings(client, ["first", "second"])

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
    monkeypatch.setattr(backend_config, "DEFAULT_EMBEDDING_DIMENSIONS", 1)
    client = Mock()
    client.embeddings.create.return_value = Mock(
        data=[
            Mock(index=indexes[0], embedding=[1.0]),
            Mock(index=indexes[1], embedding=[2.0]),
        ]
    )

    with pytest.raises(RuntimeError, match="indexes"):
        create_embeddings(client, ["first", "second"])


def test_load_openai_client_settings_applies_overrides(monkeypatch):
    monkeypatch.setenv("GATEWAY_KEY", "test-key")
    monkeypatch.setenv("GATEWAY_URL", "https://gateway.example.test/v1")

    settings = load_openai_client_settings(
        baseUrl="https://override.example.test/v1",
        timeout=12,
        maxRetries=3,
    )

    assert settings.apiKey == "test-key"
    assert settings.baseUrl == "https://override.example.test/v1"
    assert settings.timeoutSeconds == 12
    assert settings.maxRetries == 3


def test_load_openai_client_settings_ignores_environment_retry_setting(monkeypatch):
    monkeypatch.setenv("GATEWAY_KEY", "test-key")
    monkeypatch.setenv("LLM_MAX_RETRIES", "5")

    settings = load_openai_client_settings()

    assert settings.maxRetries == DEFAULT_MAX_RETRIES


def test_load_llm_settings_rejects_invalid_backend_timeout_and_retries(monkeypatch):
    monkeypatch.setenv("GATEWAY_KEY", "test-key")
    monkeypatch.setattr(backend_config, "DEFAULT_LLM_TIMEOUT_SECONDS", 0)

    with pytest.raises(ValueError, match="timeout"):
        load_llm_settings()

    monkeypatch.setattr(backend_config, "DEFAULT_LLM_TIMEOUT_SECONDS", 60)
    monkeypatch.setattr(backend_config, "DEFAULT_LLM_MAX_RETRIES", -1)

    with pytest.raises(ValueError, match="maxRetries"):
        load_llm_settings()


@pytest.mark.parametrize("timeout", [0, -1, float("inf"), float("nan")])
def test_load_openai_client_settings_rejects_invalid_timeout(monkeypatch, timeout):
    monkeypatch.setenv("GATEWAY_KEY", "test-key")

    with pytest.raises(ValueError, match="timeout"):
        load_openai_client_settings(timeout=timeout)


def test_load_openai_client_settings_requires_api_key(monkeypatch):
    monkeypatch.delenv("GATEWAY_KEY", raising=False)

    with pytest.raises(RuntimeError, match="GATEWAY_KEY"):
        load_openai_client_settings()


def test_numeric_overrides_ignore_invalid_environment_values(monkeypatch):
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "invalid")
    monkeypatch.setenv("LLM_MAX_RETRIES", "invalid")

    settings = load_openai_client_settings(apiKey="test-key", timeout=10, maxRetries=0)

    assert settings.timeoutSeconds == 10
    assert settings.maxRetries == 0
