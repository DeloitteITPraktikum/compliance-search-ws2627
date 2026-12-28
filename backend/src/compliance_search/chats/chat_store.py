"""The chats and chat_turns tables in Supabase. Every read and write of saved chats goes through here.

Each function takes the username of the caller and only touches that user's chats.
"""

from uuid import UUID

import requests

from compliance_search.backend_config import (
    CHATS_TABLE,
    DATABASE_REQUEST_TIMEOUT_SECONDS,
    SAVE_CHAT_TURN_FUNCTION,
)
from compliance_search.clients.clients_config import load_database_api_settings
from compliance_search.clients.rest.database_api import (
    create_database_session,
    delete_table_row,
    load_all_rows,
    search_table_rows,
)
from compliance_search.clients.rest.general_rest_api import send_api_request
from compliance_search.models import AskResponse, Chat, ChatSummary


def _connection() -> tuple[requests.Session, str]:
    settings = load_database_api_settings()
    return create_database_session(settings.supabaseApiKey), settings.supabaseUrl


def save_turn(username: str, chat_id: UUID, question: str, response: AskResponse) -> None:
    """Append a question with its answer. The first question creates the chat and becomes its title.

    One database function does all of this, so a turn is saved completely or
    not at all. It fails if the chat belongs to another user.
    """
    session, supabase_url = _connection()
    send_api_request(
        session,
        "POST",
        f"{supabase_url.rstrip('/')}/rest/v1/rpc/{SAVE_CHAT_TURN_FUNCTION}",
        jsonData={
            "p_chat_id": str(chat_id),
            "p_username": username,
            "p_question": question,
            "p_response": response.model_dump(mode="json"),
        },
        timeout=DATABASE_REQUEST_TIMEOUT_SECONDS,
    )


def list_chats(username: str) -> list[ChatSummary]:
    """Return the user's chats, the most recently used first."""
    session, supabase_url = _connection()
    rows = load_all_rows(
        session, supabase_url, CHATS_TABLE,
        filters={"username": f"eq.{username}", "order": "updated_at.desc,id.asc"},
        columns="id,title,updated_at",
    )
    return [ChatSummary.model_validate(row) for row in rows]


def get_chat(username: str, chat_id: UUID) -> Chat | None:
    """Return the chat with its turns, oldest first. None if the user has no such chat."""
    session, supabase_url = _connection()
    rows = search_table_rows(
        session, supabase_url, CHATS_TABLE,
        {"id": f"eq.{chat_id}", "username": f"eq.{username}", "turns.order": "turn_number.asc"},
        columns="id,title,turns:chat_turns(question,response)",
        limit=1,
    )
    return Chat.model_validate(rows[0]) if rows else None


def delete_chat(username: str, chat_id: UUID) -> bool:
    """Delete the chat and its turns. Returns False if the user has no such chat."""
    session, supabase_url = _connection()
    owned = search_table_rows(
        session, supabase_url, CHATS_TABLE,
        {"id": f"eq.{chat_id}", "username": f"eq.{username}"},
        columns="id", limit=1,
    )
    if not owned:
        return False
    # A chat never changes its owner, so the ID is enough from here on.
    return bool(delete_table_row(session, supabase_url, CHATS_TABLE, "id", str(chat_id)))
