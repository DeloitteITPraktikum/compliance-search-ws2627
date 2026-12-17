"""FastAPI dependencies that protect routes: a logged-in user, or a logged-in admin."""

from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from compliance_search.auth import user_store
from compliance_search.auth.tokens import decode_access_token
from compliance_search.auth.user_store import StoredUser

_bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> StoredUser:
    """Return the user of a valid Bearer token. Missing, invalid or expired tokens and deleted users give 401."""
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise unauthorized
    try:
        username = decode_access_token(credentials.credentials)
    except jwt.InvalidTokenError:
        raise unauthorized from None

    user = user_store.get_user(username)
    if user is None:
        raise unauthorized
    return user


def require_admin(user: Annotated[StoredUser, Depends(get_current_user)]) -> StoredUser:
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin role required.")
    return user
