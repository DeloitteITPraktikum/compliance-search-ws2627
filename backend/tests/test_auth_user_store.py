"""Check how REST rows and database errors are mapped to user accounts."""
from dataclasses import asdict

import pytest
from requests import Response

from compliance_search.auth import user_store
from compliance_search.auth.user_store import StoredUser, UsernameTakenError
from compliance_search.clients.rest.general_rest_api import RestApiHTTPError


@pytest.fixture
def user_row():
    return {"username": "anna", "display_name": "Anna", "password_hash": "test-hash", "role": "user"}


def test_get_user_maps_the_matching_row(fake_users_api, user_row):
    fake_users_api.search_table_rows.return_value = [user_row]

    user = user_store.get_user("anna")

    assert asdict(user) == user_row
    fake_users_api.search_table_rows.assert_called_once_with(
        None, "https://db.invalid", "users", {"username": "eq.anna"}, limit=1
    )


def test_get_user_returns_none_for_an_empty_result(fake_users_api):
    assert user_store.get_user("unknown") is None


def test_create_user_sends_only_the_expected_columns(fake_users_api, user_row):
    fake_users_api.insert_table_row.return_value = [user_row]

    user_store.create_user(StoredUser(**user_row))

    fake_users_api.insert_table_row.assert_called_once_with(None, "https://db.invalid", "users", user_row)


@pytest.mark.parametrize("status, expected", [(409, UsernameTakenError), (500, RestApiHTTPError)])
def test_only_conflicts_are_translated_to_username_taken(fake_users_api, user_row, status, expected):
    response = Response()
    response.status_code = status
    fake_users_api.insert_table_row.side_effect = RestApiHTTPError(f"HTTP {status}", response=response)

    with pytest.raises(expected):
        user_store.create_user(StoredUser(**user_row))


def test_public_view_never_contains_the_hash(user_row):
    user = StoredUser(**user_row)

    assert user.to_public().model_dump() == {"username": "anna", "display_name": "Anna", "role": "user"}
