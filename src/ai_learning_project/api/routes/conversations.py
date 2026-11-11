from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from ai_learning_project.api.auth import AuthenticatedUser, require_user
from ai_learning_project.db import chats
from ai_learning_project.services.chat import delete_conversation

router = APIRouter(prefix="/v1", tags=["conversations"])

User = Annotated[AuthenticatedUser, Depends(require_user)]


@router.get("/conversations")
def list_conversations(user: User) -> list[dict]:
    return chats.list_conversations(user.user_id)


@router.get("/conversations/{thread_id}/messages")
def get_messages(thread_id: str, user: User) -> list[dict]:
    turns = chats.get_turns(user.user_id, thread_id)
    if not turns:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return turns


@router.delete("/conversations/{thread_id}", status_code=204)
def remove_conversation(thread_id: str, user: User) -> None:
    if not delete_conversation(user.user_id, thread_id):
        raise HTTPException(status_code=404, detail="Conversation not found.")
