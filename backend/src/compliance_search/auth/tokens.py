"""Signed access tokens (JWT, HS256). The token carries only the username.

The role is read from the database on every request, so a role change or a
deleted user takes effect immediately, without waiting for the token to expire.
"""

from datetime import datetime, timedelta, timezone

import jwt

from compliance_search.clients.clients_config import load_auth_settings

ALGORITHM = "HS256"


def create_access_token(username: str) -> str:
    settings = load_auth_settings()
    expires = datetime.now(timezone.utc) + timedelta(minutes=settings.tokenExpireMinutes)
    return jwt.encode({"sub": username, "exp": expires}, settings.jwtSecret, algorithm=ALGORITHM)


def decode_access_token(token: str) -> str:
    """Return the username from a valid token.

    Raises jwt.InvalidTokenError for a bad signature, an expired token or a malformed token.
    """
    settings = load_auth_settings()
    claims = jwt.decode(token, settings.jwtSecret, algorithms=[ALGORITHM], options={"require": ["sub", "exp"]})
    return claims["sub"]
