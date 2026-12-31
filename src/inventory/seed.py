"""Validate schema readiness before fixture data is configured."""

import asyncio

from inventory.infrastructure.database import database, ready


async def main() -> None:
    engine = database()
    try:
        if not await ready(engine):
            raise SystemExit("Migrate the local database before seeding")
        print("Schema ready. No fixtures configured.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
