"""Immutable inventory and reservation snapshots."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from inventory.domain.validation import (
    MAX_QUANTITY,
    DomainValidationError,
    utc_timestamp,
    validate_quantity,
    validate_sku,
)


class ReservationStatus(StrEnum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


@dataclass(frozen=True, slots=True)
class Inventory:
    sku: str
    total_received: int
    available: int
    held: int
    confirmed: int

    def __post_init__(self) -> None:
        validate_sku(self.sku)
        for field, value in (
            ("total_received", self.total_received),
            ("available", self.available),
            ("held", self.held),
            ("confirmed", self.confirmed),
        ):
            validate_quantity(value, field)
        if self.total_received != self.available + self.held + self.confirmed:
            raise DomainValidationError(
                "inventory counters must conserve total_received"
            )

    @classmethod
    def create(cls, sku: str, initial_stock: int) -> "Inventory":
        validate_quantity(initial_stock, "initial_stock", maximum=MAX_QUANTITY)
        return cls(sku, initial_stock, initial_stock, 0, 0)


@dataclass(frozen=True, slots=True)
class Reservation:
    id: UUID
    sku: str
    buyer_id: UUID
    quantity: int
    status: ReservationStatus
    created_at: datetime
    expires_at: datetime
    finalized_at: datetime | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID) or not isinstance(self.buyer_id, UUID):
            raise DomainValidationError(
                "reservation and buyer identities must be UUIDs"
            )
        validate_sku(self.sku)
        validate_quantity(self.quantity, "quantity", minimum=1, maximum=MAX_QUANTITY)
        if not isinstance(self.status, ReservationStatus):
            raise DomainValidationError("status must be a ReservationStatus")
        object.__setattr__(
            self, "created_at", utc_timestamp(self.created_at, "created_at")
        )
        object.__setattr__(
            self, "expires_at", utc_timestamp(self.expires_at, "expires_at")
        )
        if self.expires_at <= self.created_at:
            raise DomainValidationError("expires_at must be after created_at")
        if (self.status is ReservationStatus.PENDING) != (self.finalized_at is None):
            raise DomainValidationError(
                "finalized_at must be absent exactly when status is PENDING"
            )
        if self.finalized_at is not None:
            finalized = utc_timestamp(self.finalized_at, "finalized_at")
            if finalized < self.created_at:
                raise DomainValidationError("finalized_at cannot precede created_at")
            object.__setattr__(self, "finalized_at", finalized)
