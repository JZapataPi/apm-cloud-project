"""Time window helpers (pure functions, America/Bogota by default).

The database stores TIMESTAMPTZ (UTC). Day, shift and report boundaries are
computed in the plant's local time zone and passed to SQL as aware datetimes.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from app.services.errors import DomainError

# Shifts in local time: 06-14, 14-22, 22-06 (the night shift crosses midnight).
SHIFTS = (
    (6, 14, "Turno 1 (06:00-14:00)"),
    (14, 22, "Turno 2 (14:00-22:00)"),
    (22, 6, "Turno 3 (22:00-06:00)"),
)

SERIES_RANGES = {
    # range -> (lookback, bucket width as a PostgreSQL interval literal)
    "24h": (timedelta(hours=24), "15 minutes"),
    "7d": (timedelta(days=7), "1 hour"),
}


@dataclass(frozen=True)
class Window:
    start: datetime
    end: datetime
    label: str


def _at(d: date, hour: int, tz: ZoneInfo) -> datetime:
    return datetime.combine(d, time(hour=hour), tzinfo=tz)


def _ensure_aware(now: datetime) -> datetime:
    return now if now.tzinfo is not None else now.replace(tzinfo=timezone.utc)


def day_window(now: datetime, tz: ZoneInfo) -> Window:
    """Local calendar day containing `now`: [00:00, next day 00:00)."""
    local = _ensure_aware(now).astimezone(tz)
    d = local.date()
    return Window(_at(d, 0, tz), _at(d + timedelta(days=1), 0, tz), f"Día {d.isoformat()}")


def shift_window(now: datetime, tz: ZoneInfo) -> Window:
    """Shift containing `now` (06-14, 14-22, 22-06 local time)."""
    local = _ensure_aware(now).astimezone(tz)
    d = local.date()
    h = local.hour
    if 6 <= h < 14:
        return Window(_at(d, 6, tz), _at(d, 14, tz), SHIFTS[0][2])
    if 14 <= h < 22:
        return Window(_at(d, 14, tz), _at(d, 22, tz), SHIFTS[1][2])
    if h >= 22:
        return Window(_at(d, 22, tz), _at(d + timedelta(days=1), 6, tz), SHIFTS[2][2])
    # 00:00-05:59 belongs to the night shift that started the previous day.
    return Window(_at(d - timedelta(days=1), 22, tz), _at(d, 6, tz), SHIFTS[2][2])


def kpi_window(period: str, now: datetime, tz: ZoneInfo) -> Window:
    if period == "day":
        return day_window(now, tz)
    if period == "shift":
        return shift_window(now, tz)
    raise DomainError("Periodo no válido. Use 'day' o 'shift'.")


def series_range(range_key: str, now: datetime) -> tuple[datetime, datetime, str]:
    """Return (start, end, bucket interval) for the dashboard series."""
    try:
        lookback, bucket = SERIES_RANGES[range_key]
    except KeyError:
        raise DomainError("Rango no válido. Use '24h' o '7d'.") from None
    end = _ensure_aware(now)
    return end - lookback, end, bucket


def parse_bound(value: str | None, tz: ZoneInfo, *, is_end: bool) -> datetime | None:
    """Parse a `from`/`to` query value.

    - 'YYYY-MM-DD' is a local calendar day; as an end bound it is inclusive
      (returns the next local midnight, used with `< end`).
    - A full ISO 8601 datetime is used as-is; without offset it is local time.
    """
    if value is None or value.strip() == "":
        return None
    raw = value.strip()
    try:
        if len(raw) == 10:
            d = date.fromisoformat(raw)
            return _at(d + timedelta(days=1), 0, tz) if is_end else _at(d, 0, tz)
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        raise DomainError(
            f"Fecha no válida: '{raw}'. Use AAAA-MM-DD o ISO 8601 (AAAA-MM-DDTHH:MM:SS±HH:MM)."
        ) from None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=tz)


def resolve_range(
    date_from: str | None,
    date_to: str | None,
    tz: ZoneInfo,
    now: datetime,
    default_days: int = 30,
) -> tuple[datetime, datetime]:
    """Report range; defaults to the last `default_days` local days including today."""
    start = parse_bound(date_from, tz, is_end=False)
    end = parse_bound(date_to, tz, is_end=True)
    if end is None:
        end = day_window(now, tz).end
    if start is None:
        start = end - timedelta(days=default_days)
    if start >= end:
        raise DomainError("El rango de fechas no es válido: 'from' debe ser anterior a 'to'.")
    return start, end
