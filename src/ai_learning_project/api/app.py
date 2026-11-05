import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from ai_learning_project.api.routes.chat import router as chat_router
from ai_learning_project.api.routes.documents import router as documents_router
from ai_learning_project.api.routes.ingestion import router as ingestion_router
from ai_learning_project.retrieval.retriever import warm_up

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    warm_up()
    yield

app = FastAPI(
    title="AI Learning Project API",
    version="1.0.0",
    lifespan=lifespan
)


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(chat_router)

app.include_router(ingestion_router)

app.include_router(documents_router)
