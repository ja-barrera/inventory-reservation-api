import asyncio
import os

import pytest

from inventory.infrastructure.database import database, ready


@pytest.mark.skipif(
    "EXPECTED_READY" not in os.environ, reason="Compose integration only"
)
def test_actual_revision() -> None:
    async def check() -> None:
        engine = database()
        try:
            assert await ready(engine) is (os.environ["EXPECTED_READY"] == "yes")
        finally:
            await engine.dispose()

    asyncio.run(check())
