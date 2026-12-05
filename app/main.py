from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI

from app.config import require_settings
from app.tickets.routes import router as tickets_router

HOST = "127.0.0.1"
PORT = 8000

load_dotenv()


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    require_settings()
    yield


app = FastAPI(title="ITSM Agent", lifespan=lifespan)
app.include_router(tickets_router)


def create_server_config(port: int = PORT) -> uvicorn.Config:
    return uvicorn.Config(app, host=HOST, port=port)


def run() -> None:
    uvicorn.Server(create_server_config()).run()


if __name__ == "__main__":
    run()
