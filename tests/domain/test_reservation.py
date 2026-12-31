from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta, timezone
from typing import Any, cast
from uuid import UUID

import pytest

from inventory.domain import DomainValidationError, Reservation, ReservationStatus


@pytest.fixture
def pending() -> Reservation:
    return Reservation(
        id=UUID(int=1),
        sku="SKU-1",
        buyer_id=UUID(int=2),
        quantity=1,
        status=ReservationStatus.PENDING,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        expires_at=datetime(2026, 1, 1, 0, 5, tzinfo=UTC),
    )


@pytest.mark.parametrize("quantity", [1, 10**9])
def test_accept_positive_bounded_quantity(pending: Reservation, quantity: int) -> None:
    assert replace(pending, quantity=quantity).quantity == quantity


@pytest.mark.parametrize(
    "quantity", [0, -1, 10**9 + 1, 2**63, True, False, 1.0, "1", None]
)
def test_reject_invalid_quantity(pending: Reservation, quantity: object) -> None:
    with pytest.raises(DomainValidationError, match="quantity"):
        replace(pending, quantity=cast(int, quantity))


@pytest.mark.parametrize("field", ["id", "buyer_id"])
@pytest.mark.parametrize("value", ["00000000-0000-0000-0000-000000000001", None, 1])
def test_reject_untyped_identity(
    pending: Reservation, field: str, value: object
) -> None:
    with pytest.raises(DomainValidationError, match="UUID"):
        replace(pending, **{field: cast(Any, value)})


@pytest.mark.parametrize("sku", ["", "sku", "A" * 65, "A_B", "A\n", None])
def test_reject_invalid_reservation_sku(pending: Reservation, sku: object) -> None:
    with pytest.raises(DomainValidationError, match="sku"):
        replace(pending, sku=cast(str, sku))


def test_accept_pending_without_finalization(pending: Reservation) -> None:
    assert pending.finalized_at is None
    assert pending.status is ReservationStatus.PENDING


@pytest.mark.parametrize(
    "status",
    [
        ReservationStatus.CONFIRMED,
        ReservationStatus.CANCELLED,
        ReservationStatus.EXPIRED,
    ],
)
def test_accept_terminal_snapshot(
    pending: Reservation, status: ReservationStatus
) -> None:
    finalized = (
        pending.expires_at
        if status is ReservationStatus.EXPIRED
        else pending.created_at + timedelta(seconds=1)
    )
    reservation = replace(pending, status=status, finalized_at=finalized)
    assert reservation.status is status
    assert reservation.finalized_at == finalized


@pytest.mark.parametrize(
    "status",
    [
        ReservationStatus.CONFIRMED,
        ReservationStatus.CANCELLED,
        ReservationStatus.EXPIRED,
    ],
)
def test_reject_terminal_state_without_finalization(
    pending: Reservation, status: ReservationStatus
) -> None:
    with pytest.raises(DomainValidationError, match="finalized_at"):
        replace(pending, status=status)


def test_reject_pending_with_finalization(pending: Reservation) -> None:
    with pytest.raises(DomainValidationError, match="finalized_at"):
        replace(pending, finalized_at=pending.created_at)


@pytest.mark.parametrize("status", ["PENDING", "UNKNOWN", None, 1])
def test_reject_untyped_or_unknown_status(pending: Reservation, status: object) -> None:
    with pytest.raises(DomainValidationError, match="ReservationStatus"):
        replace(pending, status=cast(ReservationStatus, status))


@pytest.mark.parametrize("field", ["created_at", "expires_at", "finalized_at"])
@pytest.mark.parametrize("value", [datetime(2026, 1, 1), "2026-01-01T00:00:00Z", 1])
def test_reject_invalid_timestamp(
    pending: Reservation, field: str, value: object
) -> None:
    terminal = replace(
        pending, status=ReservationStatus.CONFIRMED, finalized_at=pending.created_at
    )
    with pytest.raises(DomainValidationError, match=field):
        replace(terminal, **{field: cast(Any, value)})


@pytest.mark.parametrize("field", ["created_at", "expires_at"])
def test_reject_absent_required_timestamp(pending: Reservation, field: str) -> None:
    with pytest.raises(DomainValidationError, match=field):
        replace(pending, **{field: cast(Any, None)})


@pytest.mark.parametrize("delta", [timedelta(0), timedelta(microseconds=-1)])
def test_expiry_must_follow_creation(pending: Reservation, delta: timedelta) -> None:
    with pytest.raises(DomainValidationError, match="expires_at"):
        replace(pending, expires_at=pending.created_at + delta)


def test_reject_finalization_before_creation(pending: Reservation) -> None:
    with pytest.raises(DomainValidationError, match="precede"):
        replace(
            pending,
            status=ReservationStatus.CONFIRMED,
            finalized_at=pending.created_at - timedelta(microseconds=1),
        )


def test_normalize_aware_timestamps_to_utc(pending: Reservation) -> None:
    offset = timezone(timedelta(hours=-6))
    reservation = replace(
        pending,
        status=ReservationStatus.CONFIRMED,
        created_at=pending.created_at.astimezone(offset),
        expires_at=pending.expires_at.astimezone(offset),
        finalized_at=pending.created_at.astimezone(offset),
    )
    assert reservation.created_at == pending.created_at
    assert reservation.expires_at == pending.expires_at
    assert reservation.created_at.tzinfo is UTC
    assert reservation.expires_at.tzinfo is UTC
    assert cast(datetime, reservation.finalized_at).tzinfo is UTC


@pytest.mark.parametrize(
    "field",
    [
        "id",
        "sku",
        "buyer_id",
        "quantity",
        "status",
        "created_at",
        "expires_at",
        "finalized_at",
    ],
)
def test_reservation_state_is_immutable(pending: Reservation, field: str) -> None:
    with pytest.raises(FrozenInstanceError):
        setattr(pending, field, None)
    assert pending.id == UUID(int=1)
    assert pending.sku == "SKU-1"
    assert pending.buyer_id == UUID(int=2)
    assert pending.status is ReservationStatus.PENDING
