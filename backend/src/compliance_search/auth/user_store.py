"""The users table in Supabase. Every read and write of accounts goes through here.

Usernames must already be lowercase (the request models do that), because
the table compares them as they are stored.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import requests

from compliance_search.clients.clients_config import load_database_api_settings
from compliance_search.clients.rest.database_api import (
    create_database_session,
    delete_table_row,
    insert_table_row,
    search_table_rows,
    update_table_fields,
)
from compliance_search.clients.rest.general_rest_api import RestApiHTTPError
from compliance_search.models import UserPublic, UserRole

TABLE = "users"


class UsernameTakenError(Exception):
    """A user with this username already exists."""


@dataclass(frozen=True)
class StoredUser:
    """A row of the users table. Contains the password hash, so it never goes to a client."""

    username: str
    display_name: str
    password_hash: str
    role: UserRole

    def to_public(self) -> UserPublic:
        return UserPublic(username=self.username, display_name=self.display_name, role=self.role)


def _from_row(row: Mapping[str, Any]) -> StoredUser:
    return StoredUser(
        username=row["username"],
        display_name=row["display_name"],
        password_hash=row["password_hash"],
        role=row["role"],
    )


def _connection() -> tuple[requests.Session, str]:
    settings = load_database_api_settings()
    return create_database_session(settings.supabaseApiKey), settings.supabaseUrl


def get_user(username: str) -> StoredUser | None:
    session, supabase_url = _connection()
    rows = search_table_rows(
        session, supabase_url, TABLE, {"username": f"eq.{username}"}, limit=1,
    )
    return _from_row(rows[0]) if rows else None


def list_users() -> list[StoredUser]:
    session, supabase_url = _connection()
    rows = search_table_rows(session, supabase_url, TABLE, {}, columns="username,display_name,password_hash,role")
    return [_from_row(row) for row in rows]


def create_user(user: StoredUser) -> None:
    """Insert a user. Raises UsernameTakenError if the username is already in use."""
    session, supabase_url = _connection()
    row = {
        "username": user.username,
        "display_name": user.display_name,
        "password_hash": user.password_hash,
        "role": user.role,
    }
    try:
        insert_table_row(session, supabase_url, TABLE, row)
    except RestApiHTTPError as error:
        if error.response is not None and error.response.status_code == 409:
            raise UsernameTakenError(user.username) from error
        raise


def update_user(username: str, fields: Mapping[str, str]) -> StoredUser | None:
    """Patch the given columns (display_name, role, password_hash). None if no such user."""
    session, supabase_url = _connection()
    rows = update_table_fields(
        session, supabase_url, TABLE, "username", username, fields,
        columns="username,display_name,password_hash,role",
    )
    return _from_row(rows[0]) if rows else None


def delete_user(username: str) -> bool:
    """Delete the user. Returns False if no such user existed."""
    session, supabase_url = _connection()
    deleted = delete_table_row(session, supabase_url, TABLE, "username", username)
    return bool(deleted)
