from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from ai_learning_project.config import UI_ORIGIN


def add_cors(app: FastAPI) -> None:
    """Let the browser UI, and only it, call the API."""
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[UI_ORIGIN],
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
