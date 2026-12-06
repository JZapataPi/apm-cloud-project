from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from app.services.errors import DomainError
from app.services.timewindows import (
    day_window,
    kpi_window,
    parse_bound,
    resolve_range,
    series_range,
    shift_window,
)

BOGOTA = ZoneInfo("America/Bogota")  # UTC-5, no DST


def utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


def test_day_window_uses_local_date():
    # 2025-01-02 03:00 UTC is still 2025-01-01 22:00 in Bogota.
    w = day_window(utc(2025, 1, 2, 3, 0), BOGOTA)
    assert w.start == datetime(2025, 1, 1, 0, 0, tzinfo=BOGOTA)
    assert w.end == datetime(2025, 1, 2, 0, 0, tzinfo=BOGOTA)
    assert w.start.astimezone(timezone.utc) == utc(2025, 1, 1, 5, 0)


@pytest.mark.parametrize(
    ("local_hour", "start_day", "start_hour", "end_day", "end_hour"),
    [
        (6, 10, 6, 10, 14),
        (13, 10, 6, 10, 14),
        (14, 10, 14, 10, 22),
        (21, 10, 14, 10, 22),
        (22, 10, 22, 11, 6),
        (23, 10, 22, 11, 6),
        (0, 9, 22, 10, 6),
        (5, 9, 22, 10, 6),
    ],
)
def test_shift_window(local_hour, start_day, start_hour, end_day, end_hour):
    now = datetime(2025, 3, 10, local_hour, 30, tzinfo=BOGOTA)
    w = shift_window(now, BOGOTA)
    assert w.start == datetime(2025, 3, start_day, start_hour, tzinfo=BOGOTA)
    assert w.end == datetime(2025, 3, end_day, end_hour, tzinfo=BOGOTA)
    assert w.end - w.start == timedelta(hours=8)


def test_shift_window_from_utc_input():
    # 2025-03-10 02:00 UTC = 2025-03-09 21:00 Bogota -> shift 2 of the 9th.
    w = shift_window(utc(2025, 3, 10, 2, 0), BOGOTA)
    assert w.start == datetime(2025, 3, 9, 14, tzinfo=BOGOTA)
    assert "Turno 2" in w.label


def test_kpi_window_rejects_unknown_period():
    with pytest.raises(DomainError):
        kpi_window("week", utc(2025, 1, 1), BOGOTA)


def test_series_range():
    now = utc(2025, 1, 8, 12)
    start, end, bucket = series_range("24h", now)
    assert end - start == timedelta(hours=24) and bucket == "15 minutes"
    start, end, bucket = series_range("7d", now)
    assert end - start == timedelta(days=7) and bucket == "1 hour"
    with pytest.raises(DomainError):
        series_range("30d", now)


def test_parse_bound_dates_are_local_days():
    assert parse_bound("2025-01-05", BOGOTA, is_end=False) == datetime(2025, 1, 5, tzinfo=BOGOTA)
    # Inclusive end date -> next local midnight.
    assert parse_bound("2025-01-05", BOGOTA, is_end=True) == datetime(2025, 1, 6, tzinfo=BOGOTA)


def test_parse_bound_datetimes():
    assert parse_bound("2025-01-05T10:00:00Z", BOGOTA, is_end=False) == utc(2025, 1, 5, 10)
    naive = parse_bound("2025-01-05T10:00:00", BOGOTA, is_end=False)
    assert naive == datetime(2025, 1, 5, 10, tzinfo=BOGOTA)
    assert parse_bound(None, BOGOTA, is_end=False) is None
    assert parse_bound("", BOGOTA, is_end=True) is None


def test_parse_bound_invalid():
    with pytest.raises(DomainError, match="Fecha no válida"):
        parse_bound("05/01/2025", BOGOTA, is_end=False)


def test_resolve_range_defaults_to_last_30_days():
    start, end = resolve_range(None, None, BOGOTA, utc(2025, 2, 1, 15))
    assert end == datetime(2025, 2, 2, tzinfo=BOGOTA)
    assert start == datetime(2025, 1, 3, tzinfo=BOGOTA)


def test_resolve_range_rejects_inverted():
    with pytest.raises(DomainError):
        resolve_range("2025-02-10", "2025-02-01", BOGOTA, utc(2025, 3, 1))
