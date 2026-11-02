from fastapi import APIRouter

from ai_learning_project.api.schemas import ChatRequest, ChatResponse
from ai_learning_project.services.chat import run_chat

import logging

from fastapi import APIRouter, HTTPException

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/v1",
    tags=["chat"]
)


@router.post("/chat", response_model=ChatResponse)
def handle_chat(request: ChatRequest) -> ChatResponse:
    try:
        result = run_chat(
            message=request.message,
            thread_id=request.thread_id,
        )
    except ValueError as error:
        logger.warning("Answer validation failed: %s", error)
        raise HTTPException(
            status_code=502,
            detail="Could not generate a validated answer. Please try again.",
        ) from error

    return ChatResponse(
        answer=result["answer"],
        sources=result["sources"],
    )
