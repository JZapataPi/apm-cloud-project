"""CSV export helpers (UTF-8 with BOM so Excel opens accents correctly)."""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterable, Sequence
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from fastapi.responses import Response

UTF8_BOM = "\ufeff"


def format_cell(value: Any, tz: ZoneInfo) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Sí" if value else "No"
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            value = value.astimezone(tz)
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float):
        return f"{value:.2f}"
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    return str(value)


def build_csv(headers: Sequence[str], rows: Iterable[Sequence[Any]], tz: ZoneInfo) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(headers)
    for row in rows:
        writer.writerow([format_cell(v, tz) for v in row])
    return UTF8_BOM + buf.getvalue()


def safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")
    return (cleaned or "export") + ("" if cleaned.endswith(".csv") else ".csv")


def csv_response(
    filename: str, headers: Sequence[str], rows: Iterable[Sequence[Any]], tz: ZoneInfo
) -> Response:
    return Response(
        content=build_csv(headers, rows, tz).encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_filename(filename)}"'},
    )
