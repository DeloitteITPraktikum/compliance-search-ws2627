"""Tests for the saved chats adapter, with the Supabase HTTP session replaced by a fake."""
from unittest.mock import MagicMock
from uuid import UUID

import pytest

from compliance_search import backend_config
from compliance_search.chats import chat_store
from compliance_search.models import AskResponse, Citation

CHAT_ID = UUID("11111111-1111-4111-8111-111111111111")
CITATION = Citation(
    document_id="32022R2554_EN", version="2022-12-14", article="Article 26",
    page_start=46, page_end=46, quote="at least every 3 years",
)
ANSWER = AskResponse(answer="Every three years [1].", citations=[CITATION])


@pytest.fixture
def http(monkeypatch):
    """The HTTP session. Set `request.return_value.json.return_value` to the rows Supabase returns."""
    monkeypatch.setenv("SUPABASE_API_KEY", "test")
    monkeypatch.setattr(backend_config, "DEFAULT_DATABASE_API_URL", "https://db.invalid")
    session = MagicMock()
    session.request.return_value.status_code = 200
    monkeypatch.setattr(chat_store, "create_database_session", lambda key: session)
    return session


def test_a_turn_is_saved_with_one_request_for_the_given_user(http):
    chat_store.save_turn("anna", CHAT_ID, "How often?", ANSWER)

    http.request.assert_called_once()
    method, url = http.request.call_args.args
    assert method == "POST"
    assert url.endswith("/rest/v1/rpc/save_chat_turn")
    assert http.request.call_args.kwargs["json"] == {
        "p_chat_id": str(CHAT_ID),
        "p_username": "anna",
        "p_question": "How often?",
        "p_response": ANSWER.model_dump(mode="json"),
    }


def test_the_list_only_requests_the_users_chats_newest_first(http):
    http.request.return_value.json.return_value = [
        {"id": str(CHAT_ID), "title": "How often?", "updated_at": "2026-12-28T10:00:00+00:00"},
    ]

    chat, = chat_store.list_chats("anna")

    assert (chat.id, chat.title) == (CHAT_ID, "How often?")
    params = http.request.call_args.kwargs["params"]
    assert params["username"] == "eq.anna"
    assert params["order"].startswith("updated_at.desc")


def test_an_opened_chat_restores_the_saved_answer(http):
    http.request.return_value.json.return_value = [{
        "id": str(CHAT_ID), "title": "How often?",
        "turns": [{"question": "How often?", "response": ANSWER.model_dump(mode="json")}],
    }]

    chat = chat_store.get_chat("anna", CHAT_ID)

    assert chat.turns[0].response == ANSWER
    params = http.request.call_args.kwargs["params"]
    assert (params["id"], params["username"]) == (f"eq.{CHAT_ID}", "eq.anna")
    assert params["turns.order"] == "turn_number.asc"


def test_a_chat_the_user_does_not_own_is_neither_opened_nor_deleted(http):
    http.request.return_value.json.return_value = []

    assert chat_store.get_chat("anna", CHAT_ID) is None
    assert chat_store.delete_chat("anna", CHAT_ID) is False
    for call in http.request.call_args_list:
        assert call.args[0] == "GET"
        assert call.kwargs["params"]["username"] == "eq.anna"


def test_an_own_chat_is_deleted(http):
    http.request.return_value.json.return_value = [{"id": str(CHAT_ID)}]

    assert chat_store.delete_chat("anna", CHAT_ID) is True
    assert http.request.call_args.args[0] == "DELETE"
    assert http.request.call_args.kwargs["params"] == {"id": f"eq.{CHAT_ID}"}
