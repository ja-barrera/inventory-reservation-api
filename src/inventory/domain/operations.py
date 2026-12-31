"""Calculate stock movements and reservation transitions from explicit inputs."""

from dataclasses import replace
from datetime import datetime, timedelta
from uuid import UUID

from inventory.domain.models import Inventory, Reservation, ReservationStatus
from inventory.domain.validation import (
    MAX_QUANTITY,
    DomainValidationError,
    utc_timestamp,
    validate_quantity,
)


class InsufficientStockError(ValueError):
    """Available stock cannot satisfy the requested reservation."""


class InvalidTransitionError(ValueError):
    """A reservation's state or deadline prevents the requested transition."""


def restock(inventory: Inventory, quantity: int) -> Inventory:
    validate_quantity(quantity, "quantity", minimum=1, maximum=MAX_QUANTITY)
    return replace(
        inventory,
        total_received=inventory.total_received + quantity,
        available=inventory.available + quantity,
    )


def reserve(
    inventory: Inventory,
    *,
    reservation_id: UUID,
    buyer_id: UUID,
    quantity: int,
    now: datetime,
    hold_seconds: int = 300,
) -> tuple[Inventory, Reservation]:
    validate_quantity(quantity, "quantity", minimum=1, maximum=MAX_QUANTITY)
    validate_quantity(hold_seconds, "hold_seconds", minimum=1, maximum=3600)
    created = utc_timestamp(now, "now")
    try:
        expires = created + timedelta(seconds=hold_seconds)
    except OverflowError as error:
        raise DomainValidationError(
            "hold exceeds the supported timestamp range"
        ) from error
    reservation = Reservation(
        id=reservation_id,
        sku=inventory.sku,
        buyer_id=buyer_id,
        quantity=quantity,
        status=ReservationStatus.PENDING,
        created_at=created,
        expires_at=expires,
    )
    if quantity > inventory.available:
        raise InsufficientStockError("requested quantity exceeds available stock")
    updated = replace(
        inventory,
        available=inventory.available - quantity,
        held=inventory.held + quantity,
    )
    return updated, reservation


def confirm(
    inventory: Inventory, reservation: Reservation, now: datetime
) -> tuple[Inventory, Reservation]:
    return _finalize(inventory, reservation, now, ReservationStatus.CONFIRMED)


def cancel(
    inventory: Inventory, reservation: Reservation, now: datetime
) -> tuple[Inventory, Reservation]:
    return _finalize(inventory, reservation, now, ReservationStatus.CANCELLED)


def expire(
    inventory: Inventory, reservation: Reservation, now: datetime
) -> tuple[Inventory, Reservation]:
    return _finalize(inventory, reservation, now, ReservationStatus.EXPIRED)


def _finalize(
    inventory: Inventory,
    reservation: Reservation,
    now: datetime,
    status: ReservationStatus,
) -> tuple[Inventory, Reservation]:
    if inventory.sku != reservation.sku:
        raise DomainValidationError("inventory and reservation must have the same sku")
    if reservation.status is not ReservationStatus.PENDING:
        raise InvalidTransitionError("terminal reservations cannot transition again")
    decision = utc_timestamp(now, "now")
    if decision < reservation.created_at:
        raise InvalidTransitionError("transition time cannot precede creation")
    if status is ReservationStatus.EXPIRED:
        if decision < reservation.expires_at:
            raise InvalidTransitionError("reservation is not due for expiry")
    elif decision >= reservation.expires_at:
        raise InvalidTransitionError("reservation deadline has been reached")
    if reservation.quantity > inventory.held:
        raise DomainValidationError("held stock cannot cover the reservation")
    if status is ReservationStatus.CONFIRMED:
        updated = replace(
            inventory,
            held=inventory.held - reservation.quantity,
            confirmed=inventory.confirmed + reservation.quantity,
        )
    else:
        updated = replace(
            inventory,
            held=inventory.held - reservation.quantity,
            available=inventory.available + reservation.quantity,
        )
    finalized = replace(reservation, status=status, finalized_at=decision)
    return updated, finalized
