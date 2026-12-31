from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from typing import cast
from uuid import UUID

import pytest

from inventory.domain import (
    DomainValidationError,
    InsufficientStockError,
    InvalidTransitionError,
    Inventory,
    Reservation,
    ReservationStatus,
    cancel,
    confirm,
    expire,
    reserve,
    restock,
)

Finalizer = Callable[[Inventory, Reservation, datetime], tuple[Inventory, Reservation]]
CREATED = datetime(2026, 1, 1, tzinfo=UTC)
RESERVATION_ID = UUID(int=1)
BUYER_ID = UUID(int=2)


def make_reservation(
    inventory: Inventory, quantity: int = 4, *, hold_seconds: int = 300
) -> tuple[Inventory, Reservation]:
    return reserve(
        inventory,
        reservation_id=RESERVATION_ID,
        buyer_id=BUYER_ID,
        quantity=quantity,
        now=CREATED,
        hold_seconds=hold_seconds,
    )


@pytest.fixture
def pending() -> tuple[Inventory, Reservation]:
    return make_reservation(Inventory.create("SKU", 10))


def test_restock_only_adds_to_total_and_available() -> None:
    original = Inventory("SKU", 10, 4, 3, 3)
    updated = restock(original, 5)
    assert updated == Inventory("SKU", 15, 9, 3, 3)
    assert original == Inventory("SKU", 10, 4, 3, 3)


@pytest.mark.parametrize("quantity", [1, 10**9])
def test_restock_accepts_quantity_boundaries(quantity: int) -> None:
    assert restock(Inventory.create("SKU", 0), quantity) == Inventory.create(
        "SKU", quantity
    )


def test_restock_accepts_exact_total_limit() -> None:
    assert (
        restock(Inventory("SKU", 10**15 - 1, 10**15 - 1, 0, 0), 1).total_received
        == 10**15
    )


def test_restock_rejects_total_overflow_without_changing_state() -> None:
    original = Inventory("SKU", 10**15, 10**15, 0, 0)
    with pytest.raises(DomainValidationError, match="total_received"):
        restock(original, 1)
    assert original == Inventory("SKU", 10**15, 10**15, 0, 0)


@pytest.mark.parametrize(
    "value", [0, -1, 10**9 + 1, 2**63, True, False, 1.0, "1", None]
)
def test_restock_rejects_invalid_quantity(value: object) -> None:
    original = Inventory.create("SKU", 10)
    with pytest.raises(DomainValidationError, match="quantity"):
        restock(original, cast(int, value))
    assert original == Inventory.create("SKU", 10)


def test_reserve_moves_available_to_held_and_assigns_identity() -> None:
    original = Inventory("SKU", 20, 10, 7, 3)
    updated, reservation = make_reservation(original)
    assert updated == Inventory("SKU", 20, 6, 11, 3)
    assert original == Inventory("SKU", 20, 10, 7, 3)
    assert reservation == Reservation(
        RESERVATION_ID,
        "SKU",
        BUYER_ID,
        4,
        ReservationStatus.PENDING,
        CREATED,
        CREATED + timedelta(seconds=300),
    )


@pytest.mark.parametrize("quantity", [1, 10**9])
def test_reserve_accepts_exact_available_stock(quantity: int) -> None:
    updated, reservation = make_reservation(Inventory.create("SKU", quantity), quantity)
    assert updated == Inventory("SKU", quantity, 0, quantity, 0)
    assert reservation.quantity == quantity


@pytest.mark.parametrize("available", [0, 3])
def test_reserve_rejects_insufficient_stock_without_changing_state(
    available: int,
) -> None:
    original = Inventory.create("SKU", available)
    with pytest.raises(InsufficientStockError):
        make_reservation(original)
    assert original == Inventory.create("SKU", available)


@pytest.mark.parametrize(
    "value", [0, -1, 10**9 + 1, 2**63, True, False, 1.0, "1", None]
)
def test_reserve_rejects_invalid_quantity(value: object) -> None:
    original = Inventory.create("SKU", 10)
    with pytest.raises(DomainValidationError, match="quantity"):
        make_reservation(original, cast(int, value))
    assert original == Inventory.create("SKU", 10)


@pytest.mark.parametrize("hold_seconds", [1, 300, 3600])
def test_reserve_accepts_configured_hold_duration(hold_seconds: int) -> None:
    _, reservation = make_reservation(
        Inventory.create("SKU", 10), hold_seconds=hold_seconds
    )
    assert reservation.expires_at == CREATED + timedelta(seconds=hold_seconds)


@pytest.mark.parametrize("value", [0, -1, 3601, True, False, 1.0, "300", None])
def test_reserve_rejects_invalid_hold_duration(value: object) -> None:
    original = Inventory.create("SKU", 10)
    with pytest.raises(DomainValidationError, match="hold_seconds"):
        make_reservation(original, hold_seconds=cast(int, value))
    assert original == Inventory.create("SKU", 10)


def test_reserve_rejects_expiry_timestamp_overflow() -> None:
    original = Inventory.create("SKU", 1)
    with pytest.raises(DomainValidationError, match="timestamp range"):
        reserve(
            original,
            reservation_id=RESERVATION_ID,
            buyer_id=BUYER_ID,
            quantity=1,
            now=datetime.max.replace(tzinfo=UTC),
        )
    assert original == Inventory.create("SKU", 1)


@pytest.mark.parametrize("now", [datetime(2026, 1, 1), "2026-01-01", None])
def test_reserve_rejects_invalid_creation_time(now: object) -> None:
    original = Inventory.create("SKU", 1)
    with pytest.raises(DomainValidationError, match="now"):
        reserve(
            original,
            reservation_id=RESERVATION_ID,
            buyer_id=BUYER_ID,
            quantity=1,
            now=cast(datetime, now),
        )
    assert original == Inventory.create("SKU", 1)


@pytest.mark.parametrize("invalid_identity", [None, "not-a-uuid", 1])
@pytest.mark.parametrize("field", ["reservation_id", "buyer_id"])
def test_reserve_rejects_invalid_identity(field: str, invalid_identity: object) -> None:
    original = Inventory.create("SKU", 1)
    reservation_id = (
        cast(UUID, invalid_identity) if field == "reservation_id" else RESERVATION_ID
    )
    buyer_id = cast(UUID, invalid_identity) if field == "buyer_id" else BUYER_ID
    with pytest.raises(DomainValidationError, match="UUID"):
        reserve(
            original,
            reservation_id=reservation_id,
            buyer_id=buyer_id,
            quantity=1,
            now=CREATED,
        )
    assert original == Inventory.create("SKU", 1)


@pytest.mark.parametrize("operation", [confirm, cancel, expire])
def test_terminal_movement_preserves_identity_and_conservation(
    pending: tuple[Inventory, Reservation], operation: Finalizer
) -> None:
    original, reservation = pending
    decision = (
        reservation.expires_at
        if operation is expire
        else reservation.expires_at - timedelta(microseconds=1)
    )
    updated, finalized = operation(original, reservation, decision)
    if operation is confirm:
        assert updated == Inventory("SKU", 10, 6, 0, 4)
        assert finalized.status is ReservationStatus.CONFIRMED
    else:
        assert updated == Inventory.create("SKU", 10)
        assert finalized.status is (
            ReservationStatus.CANCELLED
            if operation is cancel
            else ReservationStatus.EXPIRED
        )
    assert finalized.id == reservation.id
    assert finalized.sku == reservation.sku
    assert finalized.buyer_id == reservation.buyer_id
    assert finalized.quantity == reservation.quantity
    assert finalized.created_at == reservation.created_at
    assert finalized.expires_at == reservation.expires_at
    assert finalized.finalized_at == decision
    assert original == Inventory("SKU", 10, 6, 4, 0)
    assert reservation.status is ReservationStatus.PENDING
    assert reservation.finalized_at is None


@pytest.mark.parametrize("operation", [confirm, cancel])
@pytest.mark.parametrize("delta", [timedelta(0), timedelta(microseconds=1)])
def test_confirm_and_cancel_reject_at_or_after_deadline(
    pending: tuple[Inventory, Reservation], operation: Finalizer, delta: timedelta
) -> None:
    inventory, reservation = pending
    with pytest.raises(InvalidTransitionError, match="deadline"):
        operation(inventory, reservation, reservation.expires_at + delta)
    assert pending == (inventory, reservation)
    assert inventory.held == 4
    assert reservation.status is ReservationStatus.PENDING


def test_expire_rejects_before_deadline(pending: tuple[Inventory, Reservation]) -> None:
    inventory, reservation = pending
    with pytest.raises(InvalidTransitionError, match="not due"):
        expire(
            inventory, reservation, reservation.expires_at - timedelta(microseconds=1)
        )
    assert inventory.held == 4
    assert reservation.status is ReservationStatus.PENDING


def test_expire_releases_overdue_pending_hold(
    pending: tuple[Inventory, Reservation],
) -> None:
    inventory, reservation = pending
    decision = reservation.expires_at + timedelta(days=1)
    assert inventory.held == 4
    updated, finalized = expire(inventory, reservation, decision)
    assert updated == Inventory.create("SKU", 10)
    assert finalized.status is ReservationStatus.EXPIRED
    assert finalized.finalized_at == decision
    assert inventory.held == 4


@pytest.mark.parametrize("first", [confirm, cancel, expire])
@pytest.mark.parametrize("second", [confirm, cancel, expire])
def test_terminal_state_prevents_repeated_or_conflicting_effects(
    pending: tuple[Inventory, Reservation], first: Finalizer, second: Finalizer
) -> None:
    inventory, reservation = pending
    time = reservation.expires_at if first is expire else reservation.created_at
    terminal_inventory, terminal_reservation = first(inventory, reservation, time)
    with pytest.raises(InvalidTransitionError, match="terminal"):
        second(terminal_inventory, terminal_reservation, reservation.expires_at)
    assert terminal_inventory.total_received == (
        terminal_inventory.available
        + terminal_inventory.held
        + terminal_inventory.confirmed
    )
    assert terminal_inventory.held == 0
    assert terminal_reservation.finalized_at == time


@pytest.mark.parametrize("operation", [confirm, cancel, expire])
def test_reject_mismatched_sku(
    pending: tuple[Inventory, Reservation], operation: Finalizer
) -> None:
    inventory, reservation = pending
    mismatched = replace(inventory, sku="OTHER")
    with pytest.raises(DomainValidationError, match="same sku"):
        operation(mismatched, reservation, reservation.expires_at)
    assert mismatched.sku == "OTHER"
    assert reservation.sku == "SKU"


@pytest.mark.parametrize("operation", [confirm, cancel, expire])
def test_reject_insufficient_held_stock(
    pending: tuple[Inventory, Reservation], operation: Finalizer
) -> None:
    inventory, reservation = pending
    insufficient = replace(inventory, available=7, held=3)
    decision = reservation.expires_at if operation is expire else CREATED
    with pytest.raises(DomainValidationError, match="held stock"):
        operation(insufficient, reservation, decision)
    assert insufficient == Inventory("SKU", 10, 7, 3, 0)
    assert reservation.status is ReservationStatus.PENDING


@pytest.mark.parametrize("operation", [confirm, cancel, expire])
def test_reject_transition_time_before_creation(
    pending: tuple[Inventory, Reservation], operation: Finalizer
) -> None:
    inventory, reservation = pending
    with pytest.raises(InvalidTransitionError, match="precede"):
        operation(inventory, reservation, CREATED - timedelta(microseconds=1))
    assert inventory.held == 4
    assert reservation.status is ReservationStatus.PENDING


@pytest.mark.parametrize("operation", [confirm, cancel, expire])
@pytest.mark.parametrize("value", [datetime(2026, 1, 1), "2026-01-01", None])
def test_reject_invalid_transition_time(
    pending: tuple[Inventory, Reservation], operation: Finalizer, value: object
) -> None:
    inventory, reservation = pending
    with pytest.raises(DomainValidationError, match="now"):
        operation(inventory, reservation, cast(datetime, value))


def test_operations_normalize_explicit_time_to_utc() -> None:
    offset = timezone(timedelta(hours=-6))
    inventory, reservation = reserve(
        Inventory.create("SKU", 4),
        reservation_id=RESERVATION_ID,
        buyer_id=BUYER_ID,
        quantity=4,
        now=CREATED.astimezone(offset),
    )
    updated, confirmed = confirm(inventory, reservation, CREATED.astimezone(offset))
    assert updated == Inventory("SKU", 4, 0, 0, 4)
    assert reservation.created_at == CREATED
    assert reservation.created_at.tzinfo is UTC
    assert confirmed.finalized_at == CREATED
    assert confirmed.finalized_at.tzinfo is UTC


def test_mixed_lifecycle_preserves_other_holds_and_confirmed_stock() -> None:
    original = Inventory.create("SKU", 20)
    inventory, first = make_reservation(original, 6)
    inventory, second = reserve(
        inventory,
        reservation_id=UUID(int=3),
        buyer_id=BUYER_ID,
        quantity=4,
        now=CREATED,
    )
    inventory, third = reserve(
        inventory,
        reservation_id=UUID(int=4),
        buyer_id=BUYER_ID,
        quantity=3,
        now=CREATED,
    )
    assert inventory == Inventory("SKU", 20, 7, 13, 0)
    inventory, first = confirm(inventory, first, CREATED + timedelta(seconds=1))
    assert inventory == Inventory("SKU", 20, 7, 7, 6)
    inventory, second = cancel(inventory, second, CREATED + timedelta(seconds=1))
    assert inventory == Inventory("SKU", 20, 11, 3, 6)
    inventory = restock(inventory, 5)
    assert inventory == Inventory("SKU", 25, 16, 3, 6)
    inventory, third = expire(inventory, third, third.expires_at)
    assert inventory == Inventory("SKU", 25, 19, 0, 6)
    assert (first.status, second.status, third.status) == (
        ReservationStatus.CONFIRMED,
        ReservationStatus.CANCELLED,
        ReservationStatus.EXPIRED,
    )
    assert original == Inventory.create("SKU", 20)
