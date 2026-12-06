"""Dashboard KPIs and series, read from the SCADA tables of the shared database."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas.dashboard import (
    CurrentBatch,
    KpisOut,
    LineStatus,
    OeePoint,
    ProductionByRecipe,
    SeriesOut,
    TagValue,
    WindowOut,
)
from app.services.timewindows import kpi_window, series_range

# Normalized tags written every ~5 s by the SCADA into tag_history.
LINE_TAGS = (
    "on_maquina_bolsas",
    "count_bolsas",
    "count_bolsas_final_banda",
    "on_envasadora",
    "count_vasos",
    "count_vasos_final_banda",
    "contador_cajas_finales",
    "nEstado",
    "nCiclos",
)
COUNTER_TAGS = (
    "count_bolsas",
    "count_bolsas_final_banda",
    "count_vasos",
    "count_vasos_final_banda",
    "contador_cajas_finales",
    "nCiclos",
)
ROBOT_STATES = {0: "Reposo", 1: "Operando", 2: "Parado"}
STALE_AFTER_S = 60

# --------------------------------------------------------------------------- #
# Pure helpers
# --------------------------------------------------------------------------- #


def progress_pct(units_produced: int | None, target_units: int | None) -> float | None:
    if not target_units or target_units <= 0:
        return None
    return round((units_produced or 0) / target_units * 100, 1)


def _machine_state(value: float | None) -> str:
    if value is None:
        return "SIN_DATOS"
    return "ON" if value >= 0.5 else "OFF"


def derive_line_status(
    latest: dict[str, tuple[float | None, datetime | None]], now: datetime
) -> LineStatus:
    """Line state from the latest value of each tag. `latest[tag] = (value, ts)`."""
    tags: list[TagValue] = []
    for tag in LINE_TAGS:
        value, ts = latest.get(tag, (None, None))
        stale = ts is None or (now - ts).total_seconds() > STALE_AFTER_S
        tags.append(TagValue(tag=tag, value=value, ts=ts, stale=stale))
    by_tag = {t.tag: t for t in tags}

    robot_raw = by_tag["nEstado"].value
    robot_state = int(round(robot_raw)) if robot_raw is not None else None
    if robot_state is None:
        robot_label = "Sin datos"
    else:
        robot_label = ROBOT_STATES.get(robot_state, "Desconocido")

    timestamps = [t.ts for t in tags if t.ts is not None]
    last_update = max(timestamps) if timestamps else None
    return LineStatus(
        bags_machine=_machine_state(by_tag["on_maquina_bolsas"].value),
        cups_machine=_machine_state(by_tag["on_envasadora"].value),
        robot_state=robot_state,
        robot_state_label=robot_label,
        stale=last_update is None or (now - last_update).total_seconds() > STALE_AFTER_S,
        last_update=last_update,
        counters={tag: by_tag[tag].value for tag in COUNTER_TAGS},
        tags=tags,
    )


# --------------------------------------------------------------------------- #
# Queries (all parameters are bound)
# --------------------------------------------------------------------------- #

_PRODUCTION_SQL = text(
    """
    SELECT COALESCE(SUM(units_produced), 0) AS produced,
           COALESCE(SUM(units_packaged), 0) AS packaged
      FROM batches
     WHERE started_at >= :start AND started_at < :end
    """
)

# A batch is only "running" while the SCADA keeps updating it. If Node-RED restarts
# mid-batch, the row stays RUNNING forever (orphan). A real running batch gets an
# oee_sample every ~30 s (db_writer) regardless of machine pause; require recent
# activity (or a recent start), otherwise it is treated as an orphan: not counted/listed.
ACTIVE_RUNNING = (
    "b.status = 'RUNNING' "
    "AND COALESCE((SELECT MAX(s.ts) FROM oee_samples s WHERE s.batch_id = b.id), "
    "b.started_at) > now() - interval '10 minutes'"
)

_RUNNING_COUNT_SQL = text(f"SELECT COUNT(*) FROM batches b WHERE {ACTIVE_RUNNING}")

_COMPLETED_SQL = text(
    """
    SELECT COUNT(*) FROM batches
     WHERE status IN ('DONE', 'CLOSED') AND ended_at >= :start AND ended_at < :end
    """
)

# oee_samples is cumulative per batch: average the latest sample of each batch.
_AVG_OEE_SQL = text(
    """
    SELECT AVG(oee) AS oee, AVG(availability) AS availability,
           AVG(performance) AS performance, AVG(quality) AS quality
      FROM (
            SELECT DISTINCT ON (batch_id) batch_id, oee, availability, performance, quality
              FROM oee_samples
             WHERE ts >= :start AND ts < :end AND batch_id IS NOT NULL
             ORDER BY batch_id, ts DESC
           ) last_per_batch
    """
)

# Ignore stale "never cleared" alarms (e.g. the SCADA was restarted while they were
# active, so it stopped writing cleared_at). Only recent, still-open alarms count.
_ACTIVE_ALARMS_SQL = text(
    """
    SELECT COALESCE(severity, 'sin_severidad') AS severity, COUNT(*) AS n
      FROM alarms
     WHERE cleared_at IS NULL AND ts > now() - interval '24 hours'
     GROUP BY 1
    """
)

_CURRENT_BATCHES_SQL = text(
    f"""
    SELECT b.id, b.recipe, r.name AS recipe_name, b.route, b.status, b.started_at,
           b.target_units, b.units_produced, b.units_packaged,
           o.oee, o.availability, o.performance, o.quality, o.rate_u_min, o.ts AS oee_ts
      FROM batches b
      LEFT JOIN recipes r ON r.code = b.recipe
      LEFT JOIN LATERAL (
            SELECT s.oee, s.availability, s.performance, s.quality, s.rate_u_min, s.ts
              FROM oee_samples s
             WHERE s.batch_id = b.id
             ORDER BY s.ts DESC
             LIMIT 1
           ) o ON true
     WHERE {ACTIVE_RUNNING}
     ORDER BY b.started_at DESC NULLS LAST
    """
)

# One index lookup per tag (idx_tag_history_tag_ts); never scans the whole table.
_LATEST_TAGS_SQL = text(
    """
    SELECT t.tag, h.value, h.ts
      FROM unnest(CAST(:tags AS text[])) AS t(tag)
      LEFT JOIN LATERAL (
            SELECT value, ts FROM tag_history
             WHERE tag = t.tag
             ORDER BY ts DESC
             LIMIT 1
           ) h ON true
    """
)

_OEE_SERIES_SQL = text(
    """
    SELECT date_bin(CAST(:bucket AS interval), ts, TIMESTAMPTZ '2000-01-01 00:00:00+00') AS bucket,
           AVG(availability) AS availability, AVG(performance) AS performance,
           AVG(quality) AS quality, AVG(oee) AS oee, AVG(rate_u_min) AS rate_u_min,
           COUNT(*) AS samples
      FROM oee_samples
     WHERE ts >= :start AND ts < :end
     GROUP BY 1
     ORDER BY 1
    """
)

_PRODUCTION_BY_RECIPE_SQL = text(
    """
    SELECT b.recipe, r.name AS recipe_name,
           COALESCE(SUM(b.units_produced), 0) AS units_produced,
           COALESCE(SUM(b.units_packaged), 0) AS units_packaged,
           COUNT(*) AS batches
      FROM batches b
      LEFT JOIN recipes r ON r.code = b.recipe
     WHERE b.started_at >= :start AND b.started_at < :end
     GROUP BY 1, 2
     ORDER BY 1
    """
)


def latest_tag_values(db: Session) -> dict[str, tuple[Any, Any]]:
    rows = db.execute(_LATEST_TAGS_SQL, {"tags": list(LINE_TAGS)}).all()
    return {r.tag: (r.value, r.ts) for r in rows}


def get_kpis(db: Session, period: str, tz: ZoneInfo, now: datetime | None = None) -> KpisOut:
    now = now or datetime.now(timezone.utc)
    window = kpi_window(period, now, tz)
    params = {"start": window.start, "end": window.end}

    prod = db.execute(_PRODUCTION_SQL, params).one()
    running = db.execute(_RUNNING_COUNT_SQL).scalar_one()
    completed = db.execute(_COMPLETED_SQL, params).scalar_one()
    avg = db.execute(_AVG_OEE_SQL, params).one()
    alarms = {r.severity: int(r.n) for r in db.execute(_ACTIVE_ALARMS_SQL).all()}
    current = [
        CurrentBatch(**r, progress_pct=progress_pct(r["units_produced"], r["target_units"]))
        for r in db.execute(_CURRENT_BATCHES_SQL).mappings().all()
    ]
    line = derive_line_status(latest_tag_values(db), now)

    return KpisOut(
        window=WindowOut(period=period, label=window.label, start=window.start, end=window.end),
        generated_at=now,
        units_produced=int(prod.produced),
        units_packaged=int(prod.packaged),
        running_batches=int(running),
        completed_batches=int(completed),
        avg_oee=avg.oee,
        avg_availability=avg.availability,
        avg_performance=avg.performance,
        avg_quality=avg.quality,
        active_alarms=sum(alarms.values()),
        active_alarms_by_severity=alarms,
        current_batches=current,
        line_status=line,
    )


def get_series(db: Session, range_key: str, now: datetime | None = None) -> SeriesOut:
    now = now or datetime.now(timezone.utc)
    start, end, bucket = series_range(range_key, now)
    oee = [
        OeePoint(**r)
        for r in db.execute(
            _OEE_SERIES_SQL, {"bucket": bucket, "start": start, "end": end}
        ).mappings().all()
    ]
    production = [
        ProductionByRecipe(**r)
        for r in db.execute(_PRODUCTION_BY_RECIPE_SQL, {"start": start, "end": end})
        .mappings()
        .all()
    ]
    return SeriesOut(
        range=range_key,
        bucket=bucket,
        start=start,
        end=end,
        oee=oee,
        production_by_recipe=production,
    )
