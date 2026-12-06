"""Reports: OEE (day/week/recipe), production (day/recipe) and order compliance.

Batches are assigned to a period by their started_at in the plant time zone.
OEE uses the latest (final, cumulative) oee_samples row of each batch.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.errors import DomainError
from app.services.orders import STATUS_LABELS, compute_metrics

# Whitelisted grouping expressions (never interpolate user input into SQL).
_PERIOD_EXPR = {
    "day": "(b.started_at AT TIME ZONE :tz)::date",
    "week": "date_trunc('week', b.started_at AT TIME ZONE :tz)::date",
}

OEE_GROUPS = ("day", "week", "recipe")
PRODUCTION_GROUPS = ("day", "recipe")


def _group_select(group: str) -> tuple[str, str]:
    """(select list for the group columns, ORDER BY clause)."""
    if group == "recipe":
        return "b.recipe AS period, b.recipe AS recipe, r.name AS recipe_name", "1"
    expr = _PERIOD_EXPR[group]
    return f"{expr} AS period, NULL::text AS recipe, NULL::text AS recipe_name", "1"


def oee_report(
    db: Session, group: str, start: datetime, end: datetime, tz_name: str
) -> list[dict[str, Any]]:
    if group not in OEE_GROUPS:
        raise DomainError("Agrupación no válida. Use 'day', 'week' o 'recipe'.")
    cols, order = _group_select(group)
    sql = text(
        f"""
        WITH last_sample AS (
            SELECT DISTINCT ON (s.batch_id)
                   s.batch_id, s.availability, s.performance, s.quality, s.oee, s.rate_u_min
              FROM oee_samples s
             WHERE s.batch_id IN (
                    SELECT id FROM batches WHERE started_at >= :start AND started_at < :end
                   )
             ORDER BY s.batch_id, s.ts DESC
        )
        SELECT {cols},
               COUNT(*) AS batches,
               AVG(l.availability) AS availability,
               AVG(l.performance) AS performance,
               AVG(l.quality) AS quality,
               AVG(l.oee) AS oee,
               AVG(l.rate_u_min) AS rate_u_min,
               MIN(l.oee) AS oee_min,
               MAX(l.oee) AS oee_max
          FROM last_sample l
          JOIN batches b ON b.id = l.batch_id
          LEFT JOIN recipes r ON r.code = b.recipe
         GROUP BY 1, 2, 3
         ORDER BY {order}
        """
    )
    params: dict[str, Any] = {"start": start, "end": end}
    if group != "recipe":
        params["tz"] = tz_name
    return [dict(r) for r in db.execute(sql, params).mappings().all()]


def production_report(
    db: Session, group: str, start: datetime, end: datetime, tz_name: str
) -> list[dict[str, Any]]:
    if group not in PRODUCTION_GROUPS:
        raise DomainError("Agrupación no válida. Use 'day' o 'recipe'.")
    cols, order = _group_select(group)
    sql = text(
        f"""
        SELECT {cols},
               COUNT(*) AS batches,
               COALESCE(SUM(b.target_units), 0) AS target_units,
               COALESCE(SUM(b.units_produced), 0) AS units_produced,
               COALESCE(SUM(b.units_packaged), 0) AS units_packaged
          FROM batches b
          LEFT JOIN recipes r ON r.code = b.recipe
         WHERE b.started_at >= :start AND b.started_at < :end
         GROUP BY 1, 2, 3
         ORDER BY {order}
        """
    )
    params: dict[str, Any] = {"start": start, "end": end}
    if group != "recipe":
        params["tz"] = tz_name
    rows = []
    for r in db.execute(sql, params).mappings().all():
        row = dict(r)
        produced = int(row["units_produced"])
        packaged = int(row["units_packaged"])
        row["waste_units"] = produced - packaged
        row["waste_pct"] = round((produced - packaged) / produced * 100, 2) if produced else None
        rows.append(row)
    return rows


_ORDERS_SQL = text(
    """
    SELECT o.id, o.code, o.recipe_code, r.name AS recipe_name, o.status, o.priority,
           o.target_units, o.due_date, o.created_at, o.started_at, o.completed_at,
           COALESCE(m.batch_count, 0) AS batch_count,
           COALESCE(m.produced, 0) AS produced,
           COALESCE(m.packaged, 0) AS packaged
      FROM production_orders o
      LEFT JOIN recipes r ON r.code = o.recipe_code
      LEFT JOIN (
            SELECT pob.order_id, COUNT(*) AS batch_count,
                   SUM(b.units_produced) AS produced, SUM(b.units_packaged) AS packaged
              FROM production_order_batches pob
              JOIN batches b ON b.id = pob.batch_id
             GROUP BY pob.order_id
           ) m ON m.order_id = o.id
     WHERE o.created_at >= :start AND o.created_at < :end
       AND (CAST(:status AS text) IS NULL OR o.status = CAST(:status AS text))
     ORDER BY o.created_at DESC, o.id DESC
    """
)


def orders_report(
    db: Session, start: datetime, end: datetime, tz_name: str, status: str | None = None
) -> list[dict[str, Any]]:
    tz = ZoneInfo(tz_name)
    rows = []
    for r in db.execute(_ORDERS_SQL, {"start": start, "end": end, "status": status}).mappings():
        row = dict(r)
        metrics = compute_metrics(
            row["target_units"], row["produced"], row["packaged"], row["batch_count"]
        )
        row.update(metrics.model_dump())
        row["status_label"] = STATUS_LABELS.get(row["status"], row["status"])
        on_time = None
        if row["due_date"] is not None and row["completed_at"] is not None:
            on_time = row["completed_at"].astimezone(tz).date() <= row["due_date"]
        row["on_time"] = on_time
        rows.append(row)
    return rows
