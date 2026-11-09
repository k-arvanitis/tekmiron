import json
import logging
from collections.abc import Iterator

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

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
def handle_chat(request: ChatRequest) -> ChatResponse:
    try:
        result = run_chat(
            message=request.message,
            thread_id=request.thread_id,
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
    )


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


def _stream_events(request: ChatRequest) -> Iterator[str]:
    # The 200 status is already sent when streaming starts, so a failure is an event.
    try:
        for event in stream_chat(request.message, request.thread_id):
            if event["type"] == "final":
                response = ChatResponse(answer=event["answer"], sources=event["sources"])
                event = {"type": "final", **response.model_dump(mode="json")}
            yield _sse(event)
    except AnswerValidationError as error:
        logger.warning("Answer validation failed: %s", error)
        yield _sse({"type": "error", "detail": VALIDATION_FAILED})
    except Exception:
        logger.exception("Answer generation failed")
        yield _sse({"type": "error", "detail": GENERATION_FAILED})


@router.post("/chat/stream")
def handle_chat_stream(request: ChatRequest) -> StreamingResponse:
    return StreamingResponse(_stream_events(request), media_type="text/event-stream")
