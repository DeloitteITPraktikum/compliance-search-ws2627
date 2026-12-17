"""Tests for login, own profile, password change and admin user management over HTTP."""
import pytest
from fastapi.testclient import TestClient

from compliance_search.api.app import app
from compliance_search.auth.passwords import hash_password
from compliance_search.auth.user_store import StoredUser


@pytest.fixture(autouse=True)
def jwt_secret(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-secret-with-at-least-32-bytes!!")


@pytest.fixture
def seeded(fake_user_store):
    fake_user_store["admin"] = StoredUser("admin", "Ada Admin", hash_password("admin-pass-1"), "admin")
    fake_user_store["anna"] = StoredUser("anna", "Anna", hash_password("anna-pass-1"), "user")
    return fake_user_store


@pytest.fixture
def client():
    return TestClient(app)


def login(client, username, password):
    response = client.post("/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_login_returns_a_token_and_the_public_profile(client, seeded):
    response = client.post("/auth/login", json={"username": "anna", "password": "anna-pass-1"})

    body = response.json()
    assert response.status_code == 200
    assert body["token_type"] == "bearer"
    assert body["user"] == {"username": "anna", "display_name": "Anna", "role": "user"}
    assert "password_hash" not in response.text


def test_login_username_is_case_insensitive(client, seeded):
    response = client.post("/auth/login", json={"username": "  ANNA ", "password": "anna-pass-1"})

    assert response.status_code == 200


def test_wrong_password_and_unknown_user_give_the_same_answer(client, seeded):
    wrong_password = client.post("/auth/login", json={"username": "anna", "password": "nope-nope-nope"})
    unknown_user = client.post("/auth/login", json={"username": "ghost", "password": "nope-nope-nope"})

    assert wrong_password.status_code == unknown_user.status_code == 401
    assert wrong_password.json() == unknown_user.json()


def test_me_returns_the_logged_in_user(client, seeded):
    response = client.get("/auth/me", headers=login(client, "anna", "anna-pass-1"))

    assert response.json() == {"username": "anna", "display_name": "Anna", "role": "user"}


def test_me_without_a_token_is_unauthorized(client, seeded):
    assert client.get("/auth/me").status_code == 401


def test_token_of_a_deleted_user_stops_working(client, seeded):
    headers = login(client, "anna", "anna-pass-1")
    del seeded["anna"]

    assert client.get("/auth/me", headers=headers).status_code == 401


def test_user_changes_own_password(client, seeded):
    headers = login(client, "anna", "anna-pass-1")

    response = client.post(
        "/auth/change-password",
        headers=headers,
        json={"current_password": "anna-pass-1", "new_password": "anna-pass-2"},
    )

    assert response.status_code == 204
    assert client.post("/auth/login", json={"username": "anna", "password": "anna-pass-2"}).status_code == 200
    assert client.post("/auth/login", json={"username": "anna", "password": "anna-pass-1"}).status_code == 401


def test_change_password_needs_the_current_password(client, seeded):
    response = client.post(
        "/auth/change-password",
        headers=login(client, "anna", "anna-pass-1"),
        json={"current_password": "wrong-current", "new_password": "anna-pass-2"},
    )

    assert response.status_code == 400
    assert client.post("/auth/login", json={"username": "anna", "password": "anna-pass-1"}).status_code == 200


def test_new_password_must_be_at_least_eight_characters(client, seeded):
    response = client.post(
        "/auth/change-password",
        headers=login(client, "anna", "anna-pass-1"),
        json={"current_password": "anna-pass-1", "new_password": "short"},
    )

    assert response.status_code == 422


def test_stored_password_is_a_hash(client, seeded):
    client_headers = login(client, "anna", "anna-pass-1")
    client.post(
        "/auth/change-password",
        headers=client_headers,
        json={"current_password": "anna-pass-1", "new_password": "anna-pass-2"},
    )

    assert "anna-pass-2" not in seeded["anna"].password_hash


def test_user_cannot_list_users(client, seeded):
    response = client.get("/users", headers=login(client, "anna", "anna-pass-1"))

    assert response.status_code == 403


def test_admin_lists_users_without_password_hashes(client, seeded):
    response = client.get("/users", headers=login(client, "admin", "admin-pass-1"))

    assert response.status_code == 200
    assert {user["username"] for user in response.json()} == {"admin", "anna"}
    assert "password_hash" not in response.text


def test_admin_creates_a_user_who_can_log_in(client, seeded):
    headers = login(client, "admin", "admin-pass-1")

    response = client.post(
        "/users",
        headers=headers,
        json={"username": "Ben.K", "display_name": "Ben", "password": "ben-secret-1"},
    )

    assert response.status_code == 201
    assert response.json() == {"username": "ben.k", "display_name": "Ben", "role": "user"}
    assert seeded["ben.k"].password_hash != "ben-secret-1"
    login(client, "ben.k", "ben-secret-1")


def test_creating_an_existing_username_gives_conflict(client, seeded):
    response = client.post(
        "/users",
        headers=login(client, "admin", "admin-pass-1"),
        json={"username": "anna", "display_name": "Anna 2", "password": "another-pass"},
    )

    assert response.status_code == 409


def test_admin_updates_display_name_and_role(client, seeded):
    response = client.patch(
        "/users/anna",
        headers=login(client, "admin", "admin-pass-1"),
        json={"display_name": "Anna Neu", "role": "admin"},
    )

    assert response.json() == {"username": "anna", "display_name": "Anna Neu", "role": "admin"}


def test_admin_resets_another_users_password(client, seeded):
    client.patch(
        "/users/anna",
        headers=login(client, "admin", "admin-pass-1"),
        json={"password": "reset-pass-1"},
    )

    assert client.post("/auth/login", json={"username": "anna", "password": "reset-pass-1"}).status_code == 200


def test_admin_cannot_demote_or_delete_self(client, seeded):
    headers = login(client, "admin", "admin-pass-1")

    demote = client.patch("/users/admin", headers=headers, json={"role": "user"})
    delete = client.delete("/users/admin", headers=headers)

    assert demote.status_code == 400
    assert delete.status_code == 400
    assert "admin" in seeded


def test_admin_deletes_a_user(client, seeded):
    headers = login(client, "admin", "admin-pass-1")

    assert client.delete("/users/anna", headers=headers).status_code == 204
    assert "anna" not in seeded


def test_deleting_or_updating_an_unknown_user_gives_not_found(client, seeded):
    headers = login(client, "admin", "admin-pass-1")

    assert client.delete("/users/ghost", headers=headers).status_code == 404
    assert client.patch("/users/ghost", headers=headers, json={"display_name": "x"}).status_code == 404


def test_user_cannot_create_users(client, seeded):
    response = client.post(
        "/users",
        headers=login(client, "anna", "anna-pass-1"),
        json={"username": "eve", "display_name": "Eve", "password": "eve-secret-1"},
    )

    assert response.status_code == 403
    assert "eve" not in seeded
