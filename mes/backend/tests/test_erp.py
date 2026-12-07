from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.schemas.erp import LineOut
from app.services.erp import (
    PURCHASE_LABELS,
    PURCHASE_TRANSITIONS,
    SALES_LABELS,
    SALES_TRANSITIONS,
    dispatch_shortages,
    evaluate_milk,
    lines_total,
    merge_lines,
    next_code,
    suggested_purchase_qty,
    validate_transition,
)
from app.services.errors import DomainError
from app.services.inventory import finished_goods_qty, finished_goods_sku


# ---- raw-milk acceptance -----------------------------------------------------


def test_milk_within_limits_is_accepted():
    result, reasons = evaluate_milk(4, 15, False, fat_pct=3.4, density=1.031)
    assert result == "ACEPTADA"
    assert reasons == []


def test_milk_with_antibiotics_is_rejected():
    result, reasons = evaluate_milk(4, 15, True)
    assert result == "RECHAZADA"
    assert "antibióticos" in reasons[0]


@pytest.mark.parametrize(
    ("kwargs", "fragment"),
    [
        (dict(temperature=9, acidity_th=15), "temperatura"),
        (dict(temperature=4, acidity_th=19), "acidez"),
        (dict(temperature=4, acidity_th=12), "acidez"),
        (dict(temperature=4, acidity_th=15, fat_pct=2.7), "grasa"),
        (dict(temperature=4, acidity_th=15, density=1.026), "densidad"),
    ],
)
def test_milk_out_of_range_is_rejected(kwargs, fragment):
    result, reasons = evaluate_milk(antibiotics=False, **kwargs)
    assert result == "RECHAZADA"
    assert any(fragment in r for r in reasons)


def test_milk_limits_are_inclusive():
    assert evaluate_milk(6, 13, False, fat_pct=3.0, density=1.030)[0] == "ACEPTADA"
    assert evaluate_milk(6, 17, False, density=1.033)[0] == "ACEPTADA"


def test_milk_collects_every_reason():
    _, reasons = evaluate_milk(10, 20, True, fat_pct=2.5)
    assert len(reasons) == 4


# ---- purchase suggestion -----------------------------------------------------


def test_suggestion_refills_to_twice_the_minimum():
    assert suggested_purchase_qty(Decimal("300"), Decimal("1100"), "L") == Decimal("1900.00")


def test_suggestion_rounds_units_up():
    assert suggested_purchase_qty(Decimal("10.2"), Decimal("50"), "und") == Decimal("90")


def test_no_suggestion_at_or_above_minimum():
    assert suggested_purchase_qty(Decimal("50"), Decimal("50"), "kg") == 0
    assert suggested_purchase_qty(Decimal("5"), Decimal("0"), "kg") == 0


# ---- document status ---------------------------------------------------------


def test_purchase_order_flow():
    validate_transition(PURCHASE_TRANSITIONS, PURCHASE_LABELS, "DRAFT", "SENT")
    validate_transition(PURCHASE_TRANSITIONS, PURCHASE_LABELS, "SENT", "RECEIVED")
    validate_transition(PURCHASE_TRANSITIONS, PURCHASE_LABELS, "SENT", "CANCELLED")


@pytest.mark.parametrize(("current", "new"), [("DRAFT", "RECEIVED"), ("RECEIVED", "CANCELLED"), ("CANCELLED", "SENT")])
def test_purchase_order_invalid_transitions(current, new):
    with pytest.raises(DomainError, match="No se puede pasar"):
        validate_transition(PURCHASE_TRANSITIONS, PURCHASE_LABELS, current, new)


def test_same_status_is_rejected():
    with pytest.raises(DomainError, match="ya está"):
        validate_transition(SALES_TRANSITIONS, SALES_LABELS, "PENDING", "PENDING")


def test_dispatched_sales_order_is_final():
    with pytest.raises(DomainError):
        validate_transition(SALES_TRANSITIONS, SALES_LABELS, "DISPATCHED", "CANCELLED")


# ---- codes, lines and totals -------------------------------------------------


def test_next_code_continues_the_daily_sequence():
    day = date(2026, 12, 7)
    assert next_code("OC", day, []) == "OC-20261207-001"
    assert next_code("OC", day, ["OC-20261207-001", "OC-20261207-009", "OC-20261206-050"]) == "OC-20261207-010"


def test_merge_lines_adds_repeated_items():
    lines = [
        SimpleNamespace(item_id=1, quantity=10, unit_cost=100),
        SimpleNamespace(item_id=2, quantity=5, unit_cost=None),
        SimpleNamespace(item_id=1, quantity=2.5, unit_cost=120),
    ]
    merged = merge_lines(lines)
    assert merged[1] == (Decimal("12.5"), Decimal("120"))
    assert merged[2] == (Decimal("5"), None)


def test_merge_lines_reads_sale_prices():
    merged = merge_lines([SimpleNamespace(item_id=7, quantity=3, unit_price=2200)])
    assert merged[7] == (Decimal("3"), Decimal("2200"))


def test_lines_total():
    assert lines_total([(10, 100), (2, 50)]) == Decimal("1100")
    assert lines_total([(10, None)]) is None


def test_dispatch_shortages_lists_missing_stock():
    def line(qty, stock):
        return LineOut(item_id=1, sku="PT-YB-200", item_name="Yogurt bolsa", uom="und", quantity=qty, current_stock=stock)

    assert dispatch_shortages([line(10, 20)]) == []
    assert dispatch_shortages([line(30, 20)]) == ["Yogurt bolsa: pedido 30 und, disponible 20"]


# ---- production receipt ------------------------------------------------------


def test_finished_goods_sku():
    assert finished_goods_sku("YV-150") == "PT-YV-150"


def test_finished_goods_prefers_packaged_units():
    assert finished_goods_qty(120, 110) == Decimal("110")
    assert finished_goods_qty(120, 0) == Decimal("120")
    assert finished_goods_qty(None, None) == Decimal("0")
