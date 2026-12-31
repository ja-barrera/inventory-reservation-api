from dataclasses import FrozenInstanceError, replace
from decimal import Decimal
from typing import Any, cast

import pytest

from inventory.domain import DomainValidationError, Inventory


@pytest.mark.parametrize("quantity", [0, 1, 10**9])
def test_initial_stock_is_available(quantity: int) -> None:
    inventory = Inventory.create("SKU-1", quantity)
    assert inventory == Inventory("SKU-1", quantity, quantity, 0, 0)


@pytest.mark.parametrize("sku", ["A", "SKU-01", "9", "-", "A" * 64])
def test_accept_canonical_sku(sku: str) -> None:
    assert Inventory.create(sku, 0).sku == sku


@pytest.mark.parametrize(
    "sku",
    [
        "",
        "A" * 65,
        "sku",
        "A B",
        " SKU",
        "SKU ",
        "SKU\n",
        "SKU_1",
        "Á",
        "Ａ",
        "١",
        None,
        123,
    ],
)
def test_reject_invalid_sku(sku: object) -> None:
    with pytest.raises(DomainValidationError, match="sku"):
        Inventory.create(cast(str, sku), 0)


@pytest.mark.parametrize(
    "value", [-1, 10**9 + 1, 2**63, True, False, 1.0, "1", None, Decimal(1)]
)
def test_reject_invalid_initial_stock(value: object) -> None:
    with pytest.raises(DomainValidationError, match="initial_stock"):
        Inventory.create("SKU", cast(int, value))


def test_represent_accumulated_stock_up_to_total_limit() -> None:
    inventory = Inventory("SKU", 10**15, 10**15 - 3, 1, 2)
    assert (
        inventory.total_received
        == inventory.available + inventory.held + inventory.confirmed
    )


@pytest.mark.parametrize("field", ["total_received", "available", "held", "confirmed"])
@pytest.mark.parametrize("value", [-1, 10**15 + 1, 2**63, True, 1.0, "1", None])
def test_reject_invalid_counter(field: str, value: object) -> None:
    inventory = Inventory("SKU", 3, 1, 1, 1)
    with pytest.raises(DomainValidationError, match=field):
        replace(inventory, **{field: cast(Any, value)})
    assert inventory == Inventory("SKU", 3, 1, 1, 1)


@pytest.mark.parametrize(
    ("total", "available", "held", "confirmed"),
    [(1, 0, 0, 0), (0, 1, 0, 0), (10**15, 10**15, 10**15, 10**15)],
)
def test_reject_unbalanced_counters(
    total: int, available: int, held: int, confirmed: int
) -> None:
    with pytest.raises(DomainValidationError, match="conserve"):
        Inventory("SKU", total, available, held, confirmed)


@pytest.mark.parametrize(
    "field", ["sku", "total_received", "available", "held", "confirmed"]
)
def test_inventory_state_is_immutable(field: str) -> None:
    inventory = Inventory.create("SKU", 1)
    with pytest.raises(FrozenInstanceError):
        setattr(inventory, field, 0)
    assert inventory == Inventory.create("SKU", 1)
