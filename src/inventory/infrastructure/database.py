import asyncio
import os
from pathlib import Path

from sqlalchemy import URL, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

REVISION = "0001"


def validate_environment() -> None:
    if os.getenv("PROFILE", "local") not in {"local", "ci"} or any(
        key.upper().startswith(("AWS_", "BOTO_", "CLOUD_", "PG", "DATABASE_URL"))
        or "ENDPOINT" in key.upper()
        for key in os.environ
    ):
        raise RuntimeError("Unexpected configuration for isolated inventory service")


def database(*, migration: bool = False) -> AsyncEngine:
    validate_environment()
    role = "migrator" if migration else "runtime"
    password = Path("/run/secrets", role).read_text().strip()
    if not password:
        raise RuntimeError("Missing local database password")
    url = URL.create("postgresql+asyncpg", role, password, "db", 5432, "inventory")
    return create_async_engine(
        url,
        pool_size=1 if migration else 24,
        max_overflow=0,
        pool_timeout=0.25,
        connect_args={"timeout": 1, "server_settings": {"statement_timeout": "1000"}},
    )


async def ready(engine: AsyncEngine) -> bool:
    try:
        async with asyncio.timeout(2):
            async with engine.connect() as connection:
                result = await connection.execute(
                    text("SELECT version_num FROM public.alembic_version")
                )
                return result.scalars().all() == [REVISION]
    except (TimeoutError, OSError, SQLAlchemyError):
        return False
