"""Login, own profile, own password change, and admin user management.

Admins cannot delete or demote themselves. Because an admin is always
required to act here, this keeps at least one admin in the database.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status

from compliance_search.auth import user_store
from compliance_search.auth.dependencies import get_current_user, require_admin
from compliance_search.auth.passwords import hash_password, verify_password
from compliance_search.auth.tokens import create_access_token
from compliance_search.auth.user_store import StoredUser, UsernameTakenError
from compliance_search.models import (
    ChangePasswordRequest,
    CreateUserRequest,
    LoginRequest,
    TokenResponse,
    UpdateUserRequest,
    UserPublic,
)

router = APIRouter()

CurrentUser = Annotated[StoredUser, Depends(get_current_user)]
AdminUser = Annotated[StoredUser, Depends(require_admin)]


@router.post("/auth/login")
def login(request: LoginRequest) -> TokenResponse:
    # The same message for an unknown user and a wrong password, so the API does not reveal which usernames exist.
    user = user_store.get_user(request.username)
    if user is None or not verify_password(request.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Wrong username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return TokenResponse(access_token=create_access_token(user.username), user=user.to_public())


@router.get("/auth/me")
def me(user: CurrentUser) -> UserPublic:
    return user.to_public()


@router.post("/auth/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(request: ChangePasswordRequest, user: CurrentUser) -> Response:
    """Change the caller's own password. Only the current password is accepted, not an admin override."""
    if not verify_password(request.current_password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is wrong.")
    user_store.update_user(user.username, {"password_hash": hash_password(request.new_password)})
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/users")
def list_users(_admin: AdminUser) -> list[UserPublic]:
    return [user.to_public() for user in user_store.list_users()]


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(request: CreateUserRequest, _admin: AdminUser) -> UserPublic:
    user = StoredUser(
        username=request.username,
        display_name=request.display_name,
        password_hash=hash_password(request.password),
        role=request.role,
    )
    try:
        user_store.create_user(user)
    except UsernameTakenError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username is already taken.") from None
    return user.to_public()


@router.patch("/users/{username}")
def update_user(username: str, request: UpdateUserRequest, admin: AdminUser) -> UserPublic:
    username = username.lower()
    if username == admin.username and request.role == "user":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot remove your own admin role.")

    fields: dict[str, str] = {}
    if request.display_name is not None:
        fields["display_name"] = request.display_name
    if request.role is not None:
        fields["role"] = request.role
    if request.password is not None:
        fields["password_hash"] = hash_password(request.password)

    if fields:
        user = user_store.update_user(username, fields)
    else:
        user = user_store.get_user(username)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return user.to_public()


@router.delete("/users/{username}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(username: str, admin: AdminUser) -> Response:
    username = username.lower()
    if username == admin.username:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot delete your own account.")
    if not user_store.delete_user(username):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
