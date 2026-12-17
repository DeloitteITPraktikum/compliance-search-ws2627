"""Tests for access tokens: a valid token returns its username, anything else is rejected."""
import jwt
import pytest

from compliance_search.auth.tokens import ALGORITHM, create_access_token, decode_access_token
from compliance_search.clients.clients_config import load_auth_settings

SECRET = "test-secret-with-at-least-32-bytes!!"


@pytest.fixture(autouse=True)
def jwt_secret(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", SECRET)
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", "5")


def test_token_returns_its_username():
    assert decode_access_token(create_access_token("anna")) == "anna"


def test_token_expiration_defaults_to_480_minutes(monkeypatch):
    monkeypatch.delenv("JWT_EXPIRE_MINUTES")

    assert load_auth_settings().tokenExpireMinutes == 480


def test_expired_token_is_rejected(monkeypatch):
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", "-1")

    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(create_access_token("anna"))


def test_token_signed_with_another_secret_is_rejected():
    forged = jwt.encode({"sub": "anna", "exp": 4102444800}, "another-secret-with-at-least-32-bytes!!", algorithm=ALGORITHM)

    with pytest.raises(jwt.InvalidSignatureError):
        decode_access_token(forged)


def test_token_without_expiry_is_rejected():
    no_expiry = jwt.encode({"sub": "anna"}, SECRET, algorithm=ALGORITHM)

    with pytest.raises(jwt.MissingRequiredClaimError):
        decode_access_token(no_expiry)


def test_missing_jwt_secret_is_a_clear_error(monkeypatch):
    monkeypatch.delenv("JWT_SECRET")

    with pytest.raises(RuntimeError, match="JWT_SECRET is missing"):
        create_access_token("anna")
