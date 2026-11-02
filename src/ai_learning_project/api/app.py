from fastapi import FastAPI

from ai_learning_project.api.routes.chat import router as chat_router

from ai_learning_project.api.routes.ingestion import router as ingestion_router

app = FastAPI(
    title="AI Learning Project API",
    version="1.0.0"
)


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(chat_router)

app.include_router(ingestion_router)
