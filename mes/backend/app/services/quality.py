"""Quality checks: reference ranges and result suggestion (pure)."""

from __future__ import annotations

from typing import Any

from app.services.bom import to_decimal

# Final product references (prompt.md section 5.7 / 11).
PH_MIN, PH_MAX = 4.4, 4.6
FAT_MIN, FAT_MAX = 2.6, 3.1

RESULTS = ("CONFORME", "NO_CONFORME")


def reference_ranges() -> dict[str, Any]:
    return {
        "ph": {"min": PH_MIN, "max": PH_MAX, "unit": "pH"},
        "fat_pct": {"min": FAT_MIN, "max": FAT_MAX, "unit": "%"},
        "note": "pH final 4.4–4.6; grasa 2.6–3.1 % según receta.",
    }


def _within(value: Any, low: float, high: float) -> bool:
    v = to_decimal(value)
    return to_decimal(low) <= v <= to_decimal(high)


def suggest_result(ph: Any | None, fat_pct: Any | None) -> str | None:
    """CONFORME if every provided value is within its range, NO_CONFORME if any is out.

    Returns None when neither pH nor fat was measured (result must then be given).
    """
    checks = []
    if ph is not None:
        checks.append(_within(ph, PH_MIN, PH_MAX))
    if fat_pct is not None:
        checks.append(_within(fat_pct, FAT_MIN, FAT_MAX))
    if not checks:
        return None
    return "CONFORME" if all(checks) else "NO_CONFORME"
