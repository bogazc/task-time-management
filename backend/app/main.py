from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI

from app.db.database import engine, init_db


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    try:
        await init_db()
        yield
    finally:
        await engine.dispose()


app = FastAPI(lifespan=lifespan)