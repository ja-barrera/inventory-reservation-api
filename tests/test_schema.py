import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol, cast
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection

from inventory.infrastructure.database import database

pytestmark = pytest.mark.skipif(
    os.getenv("SCHEMA_TESTS") != "yes", reason="Isolated Compose schema tests only"
)
CREATED = datetime(2026, 1, 1, tzinfo=UTC)


class SqlStateError(Protocol):
    sqlstate: str


@dataclass(frozen=True)
class Records:
    buyer: UUID
    reservation: UUID
    sku: str
    digest: bytes

    def parameters(self) -> dict[str, object]:
        return {
            "buyer": self.buyer,
            "id": self.reservation,
            "sku": self.sku,
            "digest": self.digest,
            "created": CREATED,
            "expires": CREATED + timedelta(seconds=300),
        }


async def insert_reservation(
    connection: AsyncConnection, records: Records, **changes: object
) -> None:
    parameters = (
        records.parameters()
        | {
            "id": uuid4(),
            "quantity": 4,
            "status": "PENDING",
            "finalized": None,
        }
        | changes
    )
    await connection.execute(
        text("""
        INSERT INTO reservation
        (id, sku, buyer_id, quantity, status, created_at, expires_at, finalized_at)
        VALUES (:id, :sku, :buyer, :quantity, :status, :created, :expires, :finalized)
    """),
        parameters,
    )


async def seed(connection: AsyncConnection, records: Records) -> None:
    await connection.execute(
        text("""
        INSERT INTO principal (id, role, token_digest)
        VALUES (:buyer, 'BUYER', :digest)
    """),
        records.parameters(),
    )
    await connection.execute(
        text("""
        INSERT INTO inventory (sku, total_received, available, held, confirmed)
        VALUES (:sku, 10, 6, 4, 0)
    """),
        records.parameters(),
    )
    await insert_reservation(connection, records, id=records.reservation)


@asynccontextmanager
async def fixture_connection(
    *,
    runtime: bool = False,
) -> AsyncIterator[tuple[AsyncConnection, Records]]:
    records = Records(uuid4(), uuid4(), f"T-{uuid4().hex.upper()}", uuid4().bytes * 2)
    owner = database(migration=True)
    engine = database() if runtime else owner
    committed_fixture = False
    try:
        if runtime:
            async with owner.begin() as connection:
                await seed(connection, records)
            committed_fixture = True
        async with engine.connect() as connection:
            transaction = await connection.begin()
            try:
                if not runtime:
                    await seed(connection, records)
                yield connection, records
            finally:
                await transaction.rollback()
    finally:
        if committed_fixture:
            async with owner.begin() as connection:
                await connection.execute(
                    text("DELETE FROM reservation WHERE buyer_id = :buyer"),
                    records.parameters(),
                )
                await connection.execute(
                    text("DELETE FROM inventory WHERE sku = :sku"), records.parameters()
                )
                await connection.execute(
                    text("DELETE FROM principal WHERE id = :buyer"),
                    records.parameters(),
                )
        if runtime:
            await engine.dispose()
        await owner.dispose()


async def expect_error(
    connection: AsyncConnection,
    statement: str,
    records: Records,
    sqlstate: str,
) -> None:
    with pytest.raises(DBAPIError) as caught:
        async with connection.begin_nested():
            await connection.execute(text(statement), records.parameters())
    assert cast(SqlStateError, caught.value.orig).sqlstate == sqlstate


def test_schema_revision_valid_rows_and_indexes() -> None:
    async def check() -> None:
        async with fixture_connection() as (connection, records):
            assert (
                await connection.scalar(text("SELECT version_num FROM alembic_version"))
                == "0002"
            )
            principal = (
                await connection.execute(
                    text(
                        "SELECT role, active, token_digest FROM principal WHERE id = :buyer"
                    ),
                    records.parameters(),
                )
            ).one()
            assert principal == ("BUYER", True, records.digest)
            row = (
                await connection.execute(
                    text("""
                SELECT i.total_received, i.available, i.held, i.confirmed,
                       r.quantity, r.status, r.created_at, r.expires_at, r.finalized_at
                FROM inventory i JOIN reservation r USING (sku) WHERE r.id = :id
            """),
                    records.parameters(),
                )
            ).one()
            assert row == (
                10,
                6,
                4,
                0,
                4,
                "PENDING",
                CREATED,
                CREATED + timedelta(seconds=300),
                None,
            )
            indexes: dict[str, str] = dict(
                (
                    await connection.execute(
                        text("""
                SELECT indexname, indexdef FROM pg_indexes
                WHERE schemaname = 'public' AND tablename = 'reservation'
            """)
                    )
                ).all()
            )
            assert "(sku, status)" in indexes["ix_reservation_sku_status"]
            assert "(buyer_id, id)" in indexes["ix_reservation_buyer_id_id"]
            partial = indexes["ix_reservation_pending_expiry"]
            assert (
                "(expires_at, id)" in partial
                and "WHERE" in partial
                and "PENDING" in partial
            )
            owners = (
                (
                    await connection.execute(
                        text("""
                SELECT tableowner FROM pg_tables WHERE schemaname = 'public'
                AND tablename IN ('principal', 'inventory', 'reservation')
            """)
                    )
                )
                .scalars()
                .all()
            )
            assert owners == ["migrator"] * 3

    asyncio.run(check())


@pytest.mark.parametrize("sku", ["", "A" * 65, "sku", "A B", "A_B", "A\n", "Á", "Ａ"])
def test_database_rejects_invalid_sku(sku: str) -> None:
    async def check() -> None:
        async with fixture_connection() as (connection, _records):
            with pytest.raises(DBAPIError) as caught:
                async with connection.begin_nested():
                    await connection.execute(
                        text("""
                        INSERT INTO inventory (sku, total_received, available, held, confirmed)
                        VALUES (:sku, 0, 0, 0, 0)
                    """),
                        {"sku": sku},
                    )
            assert cast(SqlStateError, caught.value.orig).sqlstate == "23514"

    asyncio.run(check())


@pytest.mark.parametrize("column", ["total_received", "available", "held", "confirmed"])
@pytest.mark.parametrize("value", ["-1", "1000000000000001", "9223372036854775808"])
def test_database_rejects_counter_bounds(column: str, value: str) -> None:
    async def check() -> None:
        async with fixture_connection() as (connection, records):
            expected = "22003" if value == "9223372036854775808" else "23514"
            await expect_error(
                connection,
                f"UPDATE inventory SET {column} = {value} WHERE sku = :sku",
                records,
                expected,
            )

    asyncio.run(check())


@pytest.mark.parametrize("column", ["total_received", "available", "held", "confirmed"])
def test_database_rejects_null_counter(column: str) -> None:
    async def check() -> None:
        async with fixture_connection() as (connection, records):
            await expect_error(
                connection,
                f"UPDATE inventory SET {column} = NULL WHERE sku = :sku",
                records,
                "23502",
            )

    asyncio.run(check())


@pytest.mark.parametrize("quantity", [1, 10**9])
def test_database_accepts_quantity_total_and_sku_boundaries(quantity: int) -> None:
    async def check() -> None:
        async with fixture_connection() as (connection, records):
            await connection.execute(
                text("""
                INSERT INTO inventory (sku, total_received, available, held, confirmed)
                VALUES (:sku, 1000000000000000, 1000000000000000 - :quantity, :quantity, 0)
            """),
                {"sku": "A" * 64, "quantity": quantity},
            )
            await insert_reservation(
                connection, records, sku="A" * 64, quantity=quantity
            )
            assert (
                await connection.scalar(
                    text("SELECT total_received FROM inventory WHERE sku = :sku"),
                    {"sku": "A" * 64},
                )
                == 10**15
            )

    asyncio.run(check())


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE inventory SET total_received = 11 WHERE sku = :sku",
        "UPDATE inventory SET total_received = 1000000000000000, available = 1000000000000000, held = 1000000000000000, confirmed = 1000000000000000 WHERE sku = :sku",
    ],
)
def test_database_rejects_unbalanced_counters_without_overflow(statement: str) -> None:
    async def check() -> None:
        async with fixture_connection() as (connection, records):
            await expect_error(connection, statement, records, "23514")

    asyncio.run(check())


@pytest.mark.parametrize(
    ("changes", "sqlstate"),
    [
        ({"quantity": 0}, "23514"),
        ({"quantity": -1}, "23514"),
        ({"quantity": 10**9 + 1}, "23514"),
        ({"status": "UNKNOWN"}, "23514"),
        ({"status": "CONFIRMED"}, "23514"),
        ({"status": "CANCELLED"}, "23514"),
        ({"status": "EXPIRED"}, "23514"),
        ({"finalized": CREATED}, "23514"),
        ({"expires": CREATED}, "23514"),
        ({"expires": CREATED - timedelta(microseconds=1)}, "23514"),
        (
            {"status": "CONFIRMED", "finalized": CREATED - timedelta(microseconds=1)},
            "23514",
        ),
        ({"sku": "MISSING-SKU"}, "23503"),
        ({"buyer": UUID(int=0)}, "23503"),
        ({"quantity": None}, "23502"),
        ({"status": None}, "23502"),
        ({"created": None}, "23502"),
        ({"expires": None}, "23502"),
        ({"sku": None}, "23502"),
        ({"buyer": None}, "23502"),
        ({"id": None}, "23502"),
    ],
)
def test_database_rejects_invalid_reservation(
    changes: dict[str, object], sqlstate: str
) -> None:
    async def check() -> None:
        async with fixture_connection() as (connection, records):
            with pytest.raises(DBAPIError) as caught:
                async with connection.begin_nested():
                    await insert_reservation(connection, records, **changes)
            assert cast(SqlStateError, caught.value.orig).sqlstate == sqlstate

    asyncio.run(check())


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO reservation (id, sku, buyer_id, quantity, status, created_at, expires_at) VALUES (:id, :sku, :buyer, 1, 'PENDING', '-infinity', :expires)",
        "INSERT INTO reservation (id, sku, buyer_id, quantity, status, created_at, expires_at) VALUES (:id, :sku, :buyer, 1, 'PENDING', :created, 'infinity')",
        "INSERT INTO reservation (id, sku, buyer_id, quantity, status, created_at, expires_at, finalized_at) VALUES (:id, :sku, :buyer, 1, 'CONFIRMED', :created, :expires, 'infinity')",
    ],
)
def test_database_rejects_infinite_timestamps(statement: str) -> None:
    async def check() -> None:
        async with fixture_connection() as (connection, records):
            parameters = records.parameters() | {"id": uuid4()}
            with pytest.raises(DBAPIError) as caught:
                async with connection.begin_nested():
                    await connection.execute(text(statement), parameters)
            assert cast(SqlStateError, caught.value.orig).sqlstate == "23514"

    asyncio.run(check())


@pytest.mark.parametrize(
    ("statement", "sqlstate"),
    [
        ("INSERT INTO inventory SELECT * FROM inventory WHERE sku = :sku", "23505"),
        ("INSERT INTO principal SELECT * FROM principal WHERE id = :buyer", "23505"),
        ("INSERT INTO reservation SELECT * FROM reservation WHERE id = :id", "23505"),
        (
            "INSERT INTO principal (id, role, token_digest) SELECT '00000000-0000-0000-0000-000000000000'::uuid, role, token_digest FROM principal WHERE id = :buyer",
            "23505",
        ),
        ("UPDATE principal SET role = 'ADMIN' WHERE id = :buyer", "23514"),
        (
            "UPDATE principal SET token_digest = decode('00', 'hex') WHERE id = :buyer",
            "23514",
        ),
        ("UPDATE principal SET role = NULL WHERE id = :buyer", "23502"),
        ("UPDATE principal SET token_digest = NULL WHERE id = :buyer", "23502"),
        ("UPDATE principal SET active = NULL WHERE id = :buyer", "23502"),
        ("DELETE FROM inventory WHERE sku = :sku", "23503"),
        ("DELETE FROM principal WHERE id = :buyer", "23503"),
    ],
)
def test_database_rejects_duplicates_invalid_principals_and_referenced_deletion(
    statement: str,
    sqlstate: str,
) -> None:
    async def check() -> None:
        async with fixture_connection() as (connection, records):
            await expect_error(connection, statement, records, sqlstate)

    asyncio.run(check())


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE inventory SET sku = 'CHANGED' WHERE sku = :sku",
        "UPDATE principal SET id = '00000000-0000-0000-0000-000000000000' WHERE id = :buyer",
        "UPDATE reservation SET id = '00000000-0000-0000-0000-000000000000' WHERE id = :id",
        "UPDATE reservation SET sku = 'CHANGED' WHERE id = :id",
        "UPDATE reservation SET buyer_id = '00000000-0000-0000-0000-000000000000' WHERE id = :id",
        "UPDATE reservation SET quantity = quantity + 1 WHERE id = :id",
        "UPDATE reservation SET created_at = created_at + interval '1 second' WHERE id = :id",
        "UPDATE reservation SET expires_at = expires_at + interval '1 second' WHERE id = :id",
    ],
)
def test_identity_guards_apply_even_to_migration_role(statement: str) -> None:
    async def check() -> None:
        async with fixture_connection() as (connection, records):
            await expect_error(connection, statement, records, "23514")
            await connection.execute(
                text("UPDATE reservation SET sku = sku WHERE id = :id"),
                records.parameters(),
            )

    asyncio.run(check())


@pytest.mark.parametrize("status", ["CONFIRMED", "CANCELLED", "EXPIRED"])
def test_database_accepts_terminal_state_with_finalization(status: str) -> None:
    async def check() -> None:
        async with fixture_connection() as (connection, records):
            finalized = (
                CREATED + timedelta(seconds=300) if status == "EXPIRED" else CREATED
            )
            await insert_reservation(
                connection, records, status=status, finalized=finalized
            )

    asyncio.run(check())


def test_database_accepts_operator_role_and_inactive_principal() -> None:
    async def check() -> None:
        async with fixture_connection() as (connection, records):
            await connection.execute(
                text(
                    "UPDATE principal SET role = 'OPERATOR', active = false WHERE id = :buyer"
                ),
                records.parameters(),
            )
            assert (
                await connection.execute(
                    text("SELECT role, active FROM principal WHERE id = :buyer"),
                    records.parameters(),
                )
            ).one() == ("OPERATOR", False)

    asyncio.run(check())


@pytest.mark.parametrize(
    "statement",
    [
        "CREATE TABLE public.forbidden_runtime_table (id integer)",
        "ALTER TABLE inventory ADD COLUMN forbidden_runtime_column integer",
        "TRUNCATE reservation",
        "DELETE FROM reservation WHERE id = :id",
        "DELETE FROM inventory WHERE sku = :sku",
        "DELETE FROM principal WHERE id = :buyer",
        "INSERT INTO principal (id, role, token_digest) VALUES ('00000000-0000-0000-0000-000000000000', 'BUYER', :digest)",
        "UPDATE principal SET active = false WHERE id = :buyer",
        "UPDATE inventory SET sku = sku WHERE sku = :sku",
        "UPDATE reservation SET buyer_id = buyer_id WHERE id = :id",
        "UPDATE reservation SET quantity = quantity WHERE id = :id",
        "UPDATE alembic_version SET version_num = 'unexpected'",
        "DROP FUNCTION public.guard_inventory_identity()",
    ],
)
def test_runtime_cannot_manage_schema_principals_or_immutable_fields(
    statement: str,
) -> None:
    async def check() -> None:
        async with fixture_connection(runtime=True) as (connection, records):
            await expect_error(connection, statement, records, "42501")

    asyncio.run(check())


def test_runtime_can_read_and_apply_permitted_stock_updates() -> None:
    async def check() -> None:
        async with fixture_connection(runtime=True) as (connection, records):
            assert (
                await connection.scalar(
                    text("SELECT role FROM principal WHERE id = :buyer"),
                    records.parameters(),
                )
                == "BUYER"
            )
            await connection.execute(
                text("""
                UPDATE inventory SET available = 5, held = 5 WHERE sku = :sku
            """),
                records.parameters(),
            )
            await insert_reservation(connection, records, quantity=1)
            await connection.execute(
                text("""
                UPDATE reservation SET status = 'CONFIRMED', finalized_at = :created WHERE id = :id
            """),
                records.parameters(),
            )
            await connection.execute(
                text("""
                UPDATE inventory SET held = 1, confirmed = 4,
                    available = 7, total_received = 12 WHERE sku = :sku
            """),
                records.parameters(),
            )
            row = (
                await connection.execute(
                    text(
                        "SELECT total_received, available, held, confirmed FROM inventory WHERE sku = :sku"
                    ),
                    records.parameters(),
                )
            ).one()
            assert row == (12, 7, 1, 4)
            await connection.execute(
                text("""
                INSERT INTO inventory (sku, total_received, available, held, confirmed)
                VALUES (:sku || '-NEW', 0, 0, 0, 0)
            """),
                records.parameters(),
            )

    asyncio.run(check())
