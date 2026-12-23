"""Tests for password hashing: the stored value is a hash, and only the right password verifies."""
from compliance_search.auth.passwords import hash_password, verify_password


def test_hash_is_not_the_password_and_verifies():
    password_hash = hash_password("correct horse")

    assert "correct horse" not in password_hash
    assert verify_password("correct horse", password_hash)


def test_wrong_password_does_not_verify():
    password_hash = hash_password("correct horse")

    assert not verify_password("battery staple", password_hash)


def test_equal_passwords_get_different_hashes():
    assert hash_password("same-password") != hash_password("same-password")


def test_malformed_hash_does_not_verify_instead_of_raising():
    assert not verify_password("anything", "not-a-hash")
