"""Shared fixtures. Tests never write to the team's Supabase project."""
from dataclasses import replace

import pytest

from compliance_search.auth import user_store
from compliance_search.auth.user_store import StoredUser, UsernameTakenError


@pytest.fixture
def fake_user_store(monkeypatch):
    """Replace the users table with a dict keyed by username, and return the dict."""
    users: dict[str, StoredUser] = {}

    def create_user(user):
        if user.username in users:
            raise UsernameTakenError(user.username)
        users[user.username] = user

    def update_user(username, fields):
        if username not in users:
            return None
        users[username] = replace(users[username], **fields)
        return users[username]

    def delete_user(username):
        return users.pop(username, None) is not None

    monkeypatch.setattr(user_store, "get_user", lambda username: users.get(username))
    monkeypatch.setattr(user_store, "list_users", lambda: list(users.values()))
    monkeypatch.setattr(user_store, "create_user", create_user)
    monkeypatch.setattr(user_store, "update_user", update_user)
    monkeypatch.setattr(user_store, "delete_user", delete_user)
    return users
