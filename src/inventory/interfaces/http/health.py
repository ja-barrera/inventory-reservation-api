from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Response


def health(probe: Callable[[], Awaitable[bool]]) -> APIRouter:
    router = APIRouter()

    @router.get("/livez")
    async def live() -> Response:
        return Response(status_code=200)

    @router.get("/readyz")
    async def readiness() -> Response:
        return Response(status_code=200 if await probe() else 503)

    return router
