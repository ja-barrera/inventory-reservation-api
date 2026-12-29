from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from inventory.infrastructure.database import database, ready
from inventory.interfaces.http.health import health


def create_app() -> FastAPI:
    engine = database()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            await engine.dispose()

    app = FastAPI(lifespan=lifespan, openapi_url=None)
    app.include_router(health(lambda: ready(engine)))
    return app
