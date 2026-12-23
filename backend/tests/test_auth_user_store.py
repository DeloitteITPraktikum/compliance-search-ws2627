"""Tests for the users table adapter, with the REST call replaced by a fake response."""
from unittest.mock import MagicMock

import pytest

from compliance_search.auth import user_store
from compliance_search.auth.user_store import StoredUser, UsernameTakenError
from compliance_search.clients.rest.general_rest_api import RestApiHTTPError


@pytest.fixture(autouse=True)
def database(monkeypatch):
    monkeypatch.setenv("SUPABASE_API_KEY", "test")
    monkeypatch.setenv("SUPABASE_URL", "https://db.invalid")


def test_a_unique_violation_becomes_username_taken(monkeypatch):
    response = MagicMock(status_code=409)

    def conflict(*args, **kwargs):
        raise RestApiHTTPError("HTTP 409", response=response)

    monkeypatch.setattr(user_store, "insert_table_row", conflict)
    user = StoredUser("anna", "Anna", "hash", "user")

    with pytest.raises(UsernameTakenError):
        user_store.create_user(user)


def test_other_database_errors_are_not_hidden(monkeypatch):
    response = MagicMock(status_code=500)

    def broken(*args, **kwargs):
        raise RestApiHTTPError("HTTP 500", response=response)

    monkeypatch.setattr(user_store, "insert_table_row", broken)

    with pytest.raises(RestApiHTTPError):
        user_store.create_user(StoredUser("anna", "Anna", "hash", "user"))


def test_public_view_never_contains_the_hash():
    user = StoredUser("anna", "Anna", "secret-hash", "user")

    assert "secret-hash" not in user.to_public().model_dump_json()
