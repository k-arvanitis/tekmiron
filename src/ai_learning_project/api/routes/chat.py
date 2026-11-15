import json
import logging
from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from ai_learning_project.api.auth import AuthenticatedUser, require_user
from ai_learning_project.api.schemas import ChatRequest, ChatResponse
from ai_learning_project.errors import AnswerGenerationError, AnswerValidationError
from ai_learning_project.services.chat import run_chat, stream_chat

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/v1",
    tags=["chat"]
)

GENERATION_FAILED = "Could not generate an answer. Please try again."
VALIDATION_FAILED = "Could not generate a validated answer. Please try again."


@router.post("/chat", response_model=ChatResponse)
def handle_chat(
    request: ChatRequest, user: Annotated[AuthenticatedUser, Depends(require_user)]
) -> ChatResponse:
    try:
        result = run_chat(
            message=request.message,
            user_id=user.user_id,
            thread_id=request.thread_id,
            groups=user.groups,
        )
    except AnswerGenerationError as error:
        logger.warning("Answer generation failed: %s", error)
        raise HTTPException(status_code=502, detail=GENERATION_FAILED) from error
    except AnswerValidationError as error:
        logger.warning("Answer validation failed: %s", error)
        raise HTTPException(status_code=502, detail=VALIDATION_FAILED) from error


    return ChatResponse(
        answer=result["answer"],
        sources=result["sources"],
        metrics=result["metrics"],
        rounds=result["rounds"],
    )


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


def _stream_events(request: ChatRequest, user: AuthenticatedUser) -> Iterator[str]:
    # The 200 status is already sent when streaming starts, so a failure is an event.
    try:
        for event in stream_chat(
            request.message, user.user_id, request.thread_id, user.groups
        ):
            if event["type"] == "final":
                response = ChatResponse(
                    answer=event["answer"],
                    sources=event["sources"],
                    metrics=event["metrics"],
                    rounds=event["rounds"],
                )
                event = {"type": "final", **response.model_dump(mode="json")}
            yield _sse(event)
    except AnswerValidationError as error:
        logger.warning("Answer validation failed: %s", error)
        yield _sse({"type": "error", "detail": VALIDATION_FAILED})
    except Exception:
        logger.exception("Answer generation failed")
        yield _sse({"type": "error", "detail": GENERATION_FAILED})


@router.post("/chat/stream")
def handle_chat_stream(
    request: ChatRequest, user: Annotated[AuthenticatedUser, Depends(require_user)]
) -> StreamingResponse:
    return StreamingResponse(
        _stream_events(request, user), media_type="text/event-stream"
    )
