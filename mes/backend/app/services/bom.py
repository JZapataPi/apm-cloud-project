"""Bill of materials helpers (pure): theoretical consumption per batch."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

QTY_QUANT = Decimal("0.001")


def to_decimal(value: Any) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def scale_factor(units_produced: int | None, target_units: int | None) -> Decimal:
    """Fraction of a standard (target-sized) batch actually produced."""
    if not target_units or target_units <= 0:
        return Decimal("0")
    return to_decimal(units_produced or 0) / to_decimal(target_units)


def scaled_qty(qty_per_batch: Any, factor: Decimal) -> Decimal:
    return (to_decimal(qty_per_batch) * factor).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)


def scale_bom(lines: list[dict[str, Any]], factor: Decimal) -> list[dict[str, Any]]:
    """Return a copy of each BOM line with `theoretical_qty` = qty_per_batch * factor."""
    return [{**line, "theoretical_qty": scaled_qty(line["qty_per_batch"], factor)} for line in lines]
