"""Tests for listing, opening and deleting saved chats over HTTP."""
from datetime import UTC, datetime
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from compliance_search.api.app import app
from compliance_search.auth.tokens import create_access_token
from compliance_search.auth.user_store import StoredUser
from compliance_search.chats import chat_store
from compliance_search.models import AskResponse, Chat, ChatSummary, ChatTurn

CHAT_ID = UUID("11111111-1111-4111-8111-111111111111")


@pytest.fixture
def chats(monkeypatch):
    """Replace the chat tables with a dict keyed by (username, chat ID). It starts with a chat of Ben."""
    turn = ChatTurn(question="How often?", response=AskResponse(answer="Yearly.", citations=[]))
    saved = {("ben", CHAT_ID): Chat(id=CHAT_ID, title="How often?", turns=[turn])}

    def list_chats(username):
        return [
            ChatSummary(id=chat.id, title=chat.title, updated_at=datetime(2026, 12, 28, tzinfo=UTC))
            for (owner, _), chat in saved.items() if owner == username
        ]

    monkeypatch.setattr(chat_store, "list_chats", list_chats)
    monkeypatch.setattr(chat_store, "get_chat", lambda username, chat_id: saved.get((username, chat_id)))
    monkeypatch.setattr(
        chat_store, "delete_chat", lambda username, chat_id: saved.pop((username, chat_id), None) is not None,
    )
    return saved


@pytest.fixture
def client_of(monkeypatch, fake_user_store, chats):
    """Return a client that is logged in as the given user. Anna is an admin."""
    monkeypatch.setenv("JWT_SECRET", "test-secret-with-at-least-32-bytes!!")
    fake_user_store["anna"] = StoredUser("anna", "Anna", "hash", "admin")
    fake_user_store["ben"] = StoredUser("ben", "Ben", "hash", "user")
    return lambda username: TestClient(
        app, headers={"Authorization": f"Bearer {create_access_token(username)}"},
    )


def test_a_user_lists_opens_and_deletes_an_own_chat(client_of, chats):
    ben = client_of("ben")

    assert [chat["title"] for chat in ben.get("/chats").json()] == ["How often?"]
    opened = ben.get(f"/chats/{CHAT_ID}").json()
    assert opened["turns"] == [
        {"question": "How often?", "response": {"answer": "Yearly.", "citations": [], "retrieved": []}},
    ]
    assert ben.delete(f"/chats/{CHAT_ID}").status_code == 204
    assert ben.get("/chats").json() == []
    assert ben.get(f"/chats/{CHAT_ID}").status_code == 404


def test_even_an_admin_cannot_reach_the_chat_of_another_user(client_of, chats):
    anna = client_of("anna")

    assert anna.get("/chats").json() == []
    assert anna.get(f"/chats/{CHAT_ID}").status_code == 404
    assert anna.delete(f"/chats/{CHAT_ID}").status_code == 404
    assert ("ben", CHAT_ID) in chats


@pytest.mark.parametrize(("method", "path"), [
    ("GET", "/chats"), ("GET", f"/chats/{CHAT_ID}"), ("DELETE", f"/chats/{CHAT_ID}"),
])
def test_chats_need_a_login(chats, method, path):
    assert TestClient(app).request(method, path).status_code == 401
    assert chats


def test_an_invalid_chat_id_is_rejected(client_of):
    assert client_of("ben").get("/chats/not-a-uuid").status_code == 422
