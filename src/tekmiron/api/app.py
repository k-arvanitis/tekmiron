import logging
from contextlib import asynccontextmanager

import psycopg
from fastapi import Depends, FastAPI
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from tekmiron.agent import agent
from tekmiron.api.auth import SWAGGER_OAUTH_CONFIG, require_user
from tekmiron.api.cors import add_cors
from tekmiron.api.routes.admin import router as admin_router
from tekmiron.api.routes.authentication import (
    router as authentication_router,
)
from tekmiron.api.routes.chat import router as chat_router
from tekmiron.api.routes.conversations import router as conversations_router
from tekmiron.api.routes.documents import router as documents_router
from tekmiron.api.routes.ingestion import router as ingestion_router
from tekmiron.config import DATABASE_URL, SCHEMA_PATH
from tekmiron.retrieval.retriever import warm_up
from tekmiron.schemas import AgentBlock, Evidence

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    warm_up()
    with psycopg.connect(DATABASE_URL, autocommit=True) as conn:
        conn.execute(SCHEMA_PATH.read_text())

    # Only the API remembers chats across restarts. The agent is built with an
    # in-memory saver, so the eval, the CLI and the tests need no database.
    pool_settings = {"autocommit": True, "row_factory": dict_row}
    with ConnectionPool(DATABASE_URL, kwargs=pool_settings) as pool:
        checkpointer = PostgresSaver(
            pool,
            # The app's own types stored in agent state; others do not load back.
            serde=JsonPlusSerializer(
                allowed_msgpack_modules=[AgentBlock, Evidence]
            ),
        )
        checkpointer.setup()
        agent.checkpointer = checkpointer
        yield

app = FastAPI(
    title="Tekmiron API",
    version="1.0.0",
    lifespan=lifespan,
    swagger_ui_init_oauth=SWAGGER_OAUTH_CONFIG,
)

add_cors(app)


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(authentication_router)

app.include_router(chat_router, dependencies=[Depends(require_user)])

app.include_router(ingestion_router, dependencies=[Depends(require_user)])

app.include_router(documents_router, dependencies=[Depends(require_user)])

app.include_router(conversations_router, dependencies=[Depends(require_user)])

app.include_router(admin_router, dependencies=[Depends(require_user)])
