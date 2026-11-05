from fastapi import APIRouter, HTTPException

from ai_learning_project.db import chats
from ai_learning_project.services.chat import delete_conversation

router = APIRouter(prefix="/v1", tags=["conversations"])


@router.get("/conversations")
def list_conversations() -> list[dict]:
    return chats.list_conversations()


@router.get("/conversations/{thread_id}/messages")
def get_messages(thread_id: str) -> list[dict]:
    turns = chats.get_turns(thread_id)
    if not turns:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return turns


@router.delete("/conversations/{thread_id}", status_code=204)
def remove_conversation(thread_id: str) -> None:
    if not delete_conversation(thread_id):
        raise HTTPException(status_code=404, detail="Conversation not found.")
