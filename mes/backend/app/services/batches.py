"""Read helpers over the SCADA batch/OEE tables (batches, oee_samples, alarms)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Select, func, or_, select, text
from sqlalchemy.orm import Session

from app.models import (
    Alarm,
    Batch,
    OeeSample,
    ProductionOrder,
    ProductionOrderBatch,
    QualityCheck,
    Recipe,
)
from app.schemas.alarms import AlarmOut
from app.schemas.batches import (
    BatchConsumption,
    BatchDetail,
    BatchOut,
    ConsumptionLine,
    OeeSampleOut,
)
from app.schemas.common import PageParams, like_pattern
from app.schemas.orders import OrderRef
from app.schemas.quality import QualityCheckOut
from app.schemas.recipes import RecipeOut
from app.services.bom import scale_bom, scale_factor
from app.services.errors import NotFoundError
from app.services.inventory import batch_consumption_registered, bom_lines

MAX_DETAIL_SAMPLES = 5000
MAX_DETAIL_ALARMS = 500

_LATEST_OEE_SQL = text(
    """
    SELECT DISTINCT ON (batch_id)
           batch_id, ts, availability, performance, quality, oee, rate_u_min
      FROM oee_samples
     WHERE batch_id = ANY(CAST(:ids AS text[]))
     ORDER BY batch_id, ts DESC
    """
)


def latest_oee_by_batch(db: Session, batch_ids: list[str]) -> dict[str, dict[str, Any]]:
    """Latest (cumulative, i.e. final) OEE sample per batch, in a single query."""
    ids = [b for b in dict.fromkeys(batch_ids) if b]
    if not ids:
        return {}
    rows = db.execute(_LATEST_OEE_SQL, {"ids": ids}).mappings().all()
    return {r["batch_id"]: dict(r) for r in rows}


def _progress(produced: int | None, target: int | None) -> float | None:
    if not target or target <= 0:
        return None
    return round((produced or 0) / target * 100, 1)


def _batches_select() -> Select:
    return (
        select(
            Batch,
            Recipe.name.label("recipe_name"),
            ProductionOrder.id.label("order_id"),
            ProductionOrder.code.label("order_code"),
        )
        .outerjoin(Recipe, Recipe.code == Batch.recipe)
        .outerjoin(ProductionOrderBatch, ProductionOrderBatch.batch_id == Batch.id)
        .outerjoin(ProductionOrder, ProductionOrder.id == ProductionOrderBatch.order_id)
    )


def _batch_out(
    batch: Batch,
    recipe_name: str | None,
    order_id: int | None,
    order_code: str | None,
    oee: dict[str, Any] | None,
) -> dict[str, Any]:
    oee = oee or {}
    return {
        "id": batch.id,
        "recipe": batch.recipe,
        "recipe_name": recipe_name,
        "route": batch.route,
        "status": batch.status,
        "started_at": batch.started_at,
        "ended_at": batch.ended_at,
        "target_units": batch.target_units,
        "units_produced": batch.units_produced,
        "units_packaged": batch.units_packaged,
        "progress_pct": _progress(batch.units_produced, batch.target_units),
        "oee": oee.get("oee"),
        "availability": oee.get("availability"),
        "performance": oee.get("performance"),
        "quality": oee.get("quality"),
        "rate_u_min": oee.get("rate_u_min"),
        "order_id": order_id,
        "order_code": order_code,
    }


def list_batches(
    db: Session,
    params: PageParams,
    *,
    status: str | None = None,
    recipe: str | None = None,
    route: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    q: str | None = None,
) -> tuple[list[BatchOut], int]:
    stmt = _batches_select()
    if status:
        stmt = stmt.where(Batch.status == status)
    if recipe:
        stmt = stmt.where(Batch.recipe == recipe)
    if route:
        stmt = stmt.where(Batch.route == route)
    if start is not None:
        stmt = stmt.where(Batch.started_at >= start)
    if end is not None:
        stmt = stmt.where(Batch.started_at < end)
    if q and q.strip():
        stmt = stmt.where(Batch.id.ilike(like_pattern(q), escape="\\"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(
        stmt.order_by(Batch.started_at.desc().nulls_last(), Batch.id.desc())
        .offset(params.offset)
        .limit(params.page_size)
    ).all()
    oee = latest_oee_by_batch(db, [r[0].id for r in rows])
    return [BatchOut(**_batch_out(*r, oee.get(r[0].id))) for r in rows], total


def oee_samples(db: Session, batch_id: str, limit: int = MAX_DETAIL_SAMPLES) -> list[OeeSampleOut]:
    samples = db.scalars(
        select(OeeSample)
        .where(OeeSample.batch_id == batch_id)
        .order_by(OeeSample.ts.asc())
        .limit(limit)
    ).all()
    return [OeeSampleOut.model_validate(s) for s in samples]


def get_batch_or_404(db: Session, batch_id: str) -> Batch:
    batch = db.get(Batch, batch_id)
    if batch is None:
        raise NotFoundError(f"Lote {batch_id} no encontrado.")
    return batch


def get_batch_detail(db: Session, batch_id: str) -> BatchDetail:
    row = db.execute(_batches_select().where(Batch.id == batch_id)).first()
    if row is None:
        raise NotFoundError(f"Lote {batch_id} no encontrado.")
    batch, recipe_name, order_id, order_code = row
    oee = latest_oee_by_batch(db, [batch.id]).get(batch.id)
    base = _batch_out(batch, recipe_name, order_id, order_code, oee)

    recipe = db.get(Recipe, batch.recipe) if batch.recipe else None
    order = None
    if order_id is not None:
        o = db.get(ProductionOrder, order_id)
        if o is not None:
            order = OrderRef(id=o.id, code=o.code, status=o.status)

    alarms: list[AlarmOut] = []
    if batch.started_at is not None:
        until = batch.ended_at or datetime.now(timezone.utc)
        alarms = [
            AlarmOut.model_validate(a)
            for a in db.scalars(
                select(Alarm)
                # Overlap with the batch window: include alarms raised before the batch
                # that were still active during it (cleared_at IS NULL or after start).
                .where(
                    Alarm.ts <= until,
                    or_(Alarm.cleared_at.is_(None), Alarm.cleared_at >= batch.started_at),
                )
                .order_by(Alarm.ts.asc())
                .limit(MAX_DETAIL_ALARMS)
            ).all()
        ]

    checks = [
        QualityCheckOut.model_validate(c)
        for c in db.scalars(
            select(QualityCheck)
            .where(QualityCheck.batch_id == batch.id)
            .order_by(QualityCheck.checked_at.desc())
        ).all()
    ]

    target = batch.target_units or (recipe.target_units if recipe else None)
    factor = scale_factor(batch.units_produced, target)
    lines = scale_bom(bom_lines(db, batch.recipe), factor) if batch.recipe else []
    consumption = BatchConsumption(
        factor=factor,
        registered=batch_consumption_registered(db, batch.id),
        lines=[ConsumptionLine(**line) for line in lines],
    )

    return BatchDetail(
        **base,
        recipe_info=RecipeOut.model_validate(recipe) if recipe else None,
        order=order,
        oee_samples=oee_samples(db, batch.id),
        alarms=alarms,
        quality_checks=checks,
        consumption=consumption,
    )
