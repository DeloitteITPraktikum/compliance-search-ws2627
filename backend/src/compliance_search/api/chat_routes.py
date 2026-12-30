"""List, open and delete the caller's own saved chats. POST /ask saves them (see app.py).

A chat of another user gives the same 404 as an unknown one, so the API does
not reveal which chats exist. Admins get no access to other users' chats either.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status

from compliance_search.auth.dependencies import get_current_user
from compliance_search.auth.user_store import StoredUser
from compliance_search.chats import chat_store
from compliance_search.models import Chat, ChatSummary

router = APIRouter()

CurrentUser = Annotated[StoredUser, Depends(get_current_user)]


@router.get("/chats")
def list_chats(user: CurrentUser) -> list[ChatSummary]:
    return chat_store.list_chats(user.username)


@router.get("/chats/{chat_id}")
def get_chat(chat_id: UUID, user: CurrentUser) -> Chat:
    chat = chat_store.get_chat(user.username, chat_id)
    if chat is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found.")
    return chat


@router.delete("/chats/{chat_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_chat(chat_id: UUID, user: CurrentUser) -> Response:
    if not chat_store.delete_chat(user.username, chat_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
