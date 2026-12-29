"""Validate seed prerequisites. B01 has no domain data to insert."""

import asyncio

from inventory.infrastructure.database import database, ready


async def main() -> None:
    engine = database()
    try:
        if not await ready(engine):
            raise SystemExit("Migrate the local database before seeding")
        print("Schema ready. No B01 fixtures.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
