from decimal import Decimal

import pytest

from app.services.bom import scale_bom, scale_factor, scaled_qty
from app.services.errors import DomainError
from app.services.inventory import apply_movement, is_low_stock, movement_delta, stock_value


def test_in_movement_adds_stock():
    assert apply_movement(Decimal("10"), "IN", 5) == Decimal("15")


def test_out_movement_subtracts_stock():
    assert apply_movement(Decimal("10"), "OUT", 4) == Decimal("6")


def test_out_to_exactly_zero_is_allowed():
    assert apply_movement(Decimal("0.206"), "OUT", 0.206) == Decimal("0")


def test_out_below_zero_rejected():
    with pytest.raises(DomainError, match="Stock insuficiente") as exc:
        apply_movement(Decimal("3"), "OUT", 5)
    assert exc.value.status_code == 400


def test_adjust_is_signed_delta():
    assert apply_movement(Decimal("10"), "ADJUST", -2.5) == Decimal("7.5")
    assert apply_movement(Decimal("10"), "ADJUST", 3) == Decimal("13")


def test_negative_adjust_below_zero_rejected():
    with pytest.raises(DomainError):
        apply_movement(Decimal("1"), "ADJUST", -1.5)


@pytest.mark.parametrize("movement_type", ["IN", "OUT"])
@pytest.mark.parametrize("quantity", [0, -1])
def test_in_out_require_positive_quantity(movement_type, quantity):
    with pytest.raises(DomainError, match="mayor que cero"):
        movement_delta(movement_type, quantity)


def test_adjust_zero_rejected():
    with pytest.raises(DomainError, match="cero"):
        movement_delta("ADJUST", 0)


def test_unknown_type_rejected():
    with pytest.raises(DomainError):
        movement_delta("TRANSFER", 1)


def test_float_quantities_do_not_drift():
    # 0.1 + 0.2 must be exactly 0.3 (Decimal arithmetic via str conversion).
    stock = apply_movement(Decimal("0"), "IN", 0.1)
    stock = apply_movement(stock, "IN", 0.2)
    assert stock == Decimal("0.3")
    assert apply_movement(stock, "OUT", 0.3) == Decimal("0")


def test_low_stock_flag():
    assert is_low_stock(Decimal("0.5"), Decimal("0.6")) is True
    assert is_low_stock(Decimal("0.6"), Decimal("0.6")) is False
    assert is_low_stock(Decimal("0"), Decimal("0")) is False


def test_stock_value():
    assert stock_value(Decimal("10"), Decimal("1900")) == Decimal("19000")
    assert stock_value(Decimal("10"), None) is None


def test_bom_scaling():
    factor = scale_factor(1539, 3078)
    assert factor == Decimal("0.5")
    assert scaled_qty(Decimal("75.7"), factor) == Decimal("37.850")
    lines = scale_bom([{"sku": "MP-LECHE", "qty_per_batch": Decimal("550")}], factor)
    assert lines[0]["theoretical_qty"] == Decimal("275.000")
    assert lines[0]["sku"] == "MP-LECHE"


def test_bom_scaling_without_target():
    assert scale_factor(100, None) == Decimal("0")
    assert scale_factor(None, 100) == Decimal("0")
