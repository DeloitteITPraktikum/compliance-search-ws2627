"""Shared fixtures. Tests never write to the team's Supabase project."""
from dataclasses import replace

import pytest

from compliance_search.auth import user_store
from compliance_search.auth.user_store import StoredUser, UsernameTakenError


@pytest.fixture
def auth_settings(monkeypatch):
    """Use a test-only signing key and ignore any local admin credentials"""
    jwt_secret = "test-secret-with-at-least-32-bytes!"
    monkeypatch.setenv("JWT_SECRET", jwt_secret)
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", "5")
    monkeypatch.delenv("ADMIN_USERNAME", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    return jwt_secret


@pytest.fixture
def fake_users_api(monkeypatch):
    """Keep the real user adapter and replace its rest calls for adapter and outage tests"""
    from unittest.mock import Mock
    method_names = ("search_table_rows", "insert_table_row", "update_table_fields", "delete_table_row")
    mock_api = Mock(spec=method_names)
    monkeypatch.setattr(user_store, "_connection", lambda: (None, "https://db.invalid"))
    for name in method_names:
        operation = getattr(mock_api, name)
        operation.return_value = []
        monkeypatch.setattr(user_store, name, operation)
    return mock_api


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
