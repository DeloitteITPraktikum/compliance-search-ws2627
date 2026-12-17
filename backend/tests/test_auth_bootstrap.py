"""Tests for creating the first admin from the .env values at startup."""
import pytest

from compliance_search.auth.bootstrap import ensure_initial_admin
from compliance_search.auth.passwords import verify_password
from compliance_search.auth.user_store import StoredUser


@pytest.fixture(autouse=True)
def jwt_secret(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-secret-with-at-least-32-bytes!!")


def test_creates_the_admin_from_env_when_none_exists(monkeypatch, fake_user_store):
    monkeypatch.setenv("ADMIN_USERNAME", "Root")
    monkeypatch.setenv("ADMIN_PASSWORD", "root-password-1")

    ensure_initial_admin()

    admin = fake_user_store["root"]
    assert admin.role == "admin"
    assert admin.display_name == "root"
    assert verify_password("root-password-1", admin.password_hash)


def test_does_nothing_when_an_admin_already_exists(monkeypatch, fake_user_store):
    fake_user_store["boss"] = StoredUser("boss", "Boss", "hash", "admin")
    monkeypatch.setenv("ADMIN_USERNAME", "root")
    monkeypatch.setenv("ADMIN_PASSWORD", "root-password-1")

    ensure_initial_admin()

    assert set(fake_user_store) == {"boss"}


def test_running_twice_creates_only_one_admin(monkeypatch, fake_user_store):
    monkeypatch.setenv("ADMIN_USERNAME", "root")
    monkeypatch.setenv("ADMIN_PASSWORD", "root-password-1")

    ensure_initial_admin()
    ensure_initial_admin()

    assert set(fake_user_store) == {"root"}


def test_without_env_values_no_admin_is_created(monkeypatch, fake_user_store):
    monkeypatch.delenv("ADMIN_USERNAME", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)

    ensure_initial_admin()

    assert fake_user_store == {}


def test_a_taken_username_is_not_overwritten(monkeypatch, fake_user_store):
    fake_user_store["root"] = StoredUser("root", "Root", "old-hash", "user")
    monkeypatch.setenv("ADMIN_USERNAME", "root")
    monkeypatch.setenv("ADMIN_PASSWORD", "root-password-1")

    ensure_initial_admin()

    assert fake_user_store["root"] == StoredUser("root", "Root", "old-hash", "user")
