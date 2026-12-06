from datetime import date

import pytest

from app.services.errors import DomainError
from app.services.orders import (
    ALLOWED_TRANSITIONS,
    ORDER_STATUSES,
    allowed_transitions,
    can_transition,
    compute_metrics,
    next_order_code,
    validate_batch_link,
    validate_order_update,
    validate_transition,
)

ALLOWED = {
    ("DRAFT", "RELEASED"),
    ("DRAFT", "CANCELLED"),
    ("RELEASED", "IN_PROGRESS"),
    ("RELEASED", "CANCELLED"),
    ("IN_PROGRESS", "COMPLETED"),
    ("IN_PROGRESS", "CANCELLED"),
}


@pytest.mark.parametrize("current", ORDER_STATUSES)
@pytest.mark.parametrize("new", ORDER_STATUSES)
def test_transition_table(current, new):
    expected = (current, new) in ALLOWED
    assert can_transition(current, new) is expected
    if expected:
        validate_transition(current, new)
    else:
        with pytest.raises(DomainError) as exc:
            validate_transition(current, new)
        assert exc.value.status_code == 400
        assert "no permitida" in exc.value.detail


def test_final_states_have_no_transitions():
    assert ALLOWED_TRANSITIONS["COMPLETED"] == frozenset()
    assert ALLOWED_TRANSITIONS["CANCELLED"] == frozenset()
    assert allowed_transitions("DRAFT") == ["CANCELLED", "RELEASED"]


def test_unknown_status_rejected():
    with pytest.raises(DomainError):
        validate_transition("DRAFT", "PAUSED")


def test_metrics_basic():
    m = compute_metrics(target_units=1000, produced=950, packaged=900, batch_count=2)
    assert m.produced == 950
    assert m.packaged == 900
    assert m.batch_count == 2
    assert m.compliance_pct == 95.0
    assert m.waste_units == 50
    assert m.waste_pct == pytest.approx(5.26, abs=0.01)


def test_metrics_no_batches_is_null_safe():
    m = compute_metrics(target_units=1000, produced=None, packaged=None)
    assert m.produced == 0
    assert m.packaged == 0
    assert m.compliance_pct == 0.0
    assert m.waste_units == 0
    assert m.waste_pct is None


def test_metrics_zero_target():
    m = compute_metrics(target_units=0, produced=10, packaged=10)
    assert m.compliance_pct is None
    assert m.waste_pct == 0.0


def test_metrics_over_target():
    m = compute_metrics(target_units=3079, produced=3200, packaged=3150)
    assert m.compliance_pct == pytest.approx(103.93, abs=0.01)
    assert m.waste_units == 50


def test_batch_link_rules():
    validate_batch_link("RELEASED", "YB-200", "YB-200")
    validate_batch_link("IN_PROGRESS", "YB-200", "YB-200")
    with pytest.raises(DomainError, match="no coincide"):
        validate_batch_link("RELEASED", "YB-200", "YV-150")
    with pytest.raises(DomainError, match="no coincide"):
        validate_batch_link("RELEASED", "YB-200", None)
    for status in ("DRAFT", "COMPLETED", "CANCELLED"):
        with pytest.raises(DomainError):
            validate_batch_link(status, "YB-200", "YB-200")


def test_order_update_rules():
    validate_order_update("DRAFT", {"recipe_code", "target_units"})
    validate_order_update("RELEASED", {"target_units", "notes"})
    validate_order_update("COMPLETED", {"notes"})
    with pytest.raises(DomainError, match="borrador"):
        validate_order_update("RELEASED", {"recipe_code"})
    with pytest.raises(DomainError, match="finalizada"):
        validate_order_update("CANCELLED", {"priority"})


def test_next_order_code():
    day = date(2025, 3, 7)
    assert next_order_code(day, []) == "OP-20250307-001"
    assert next_order_code(day, ["OP-20250307-001", "OP-20250307-009"]) == "OP-20250307-010"
    # Codes of other days or custom codes do not affect the sequence.
    assert next_order_code(day, ["OP-20250306-050", "CUSTOM-1"]) == "OP-20250307-001"
