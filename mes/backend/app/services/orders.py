"""Production orders: status machine, planned-vs-real metrics and batch linking.

The pure functions at the top (transitions, metrics, link validation, code
generation) hold the business rules and are covered by unit tests.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import Select, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Batch, ProductionOrder, ProductionOrderBatch, Recipe
from app.schemas.common import PageParams, like_pattern
from app.schemas.orders import (
    OrderBatchOut,
    OrderCreate,
    OrderDetail,
    OrderMetrics,
    OrderOut,
    OrderUpdate,
)
from app.services.batches import latest_oee_by_batch
from app.services.errors import ConflictError, DomainError, NotFoundError

# --------------------------------------------------------------------------- #
# Pure business rules
# --------------------------------------------------------------------------- #

ORDER_STATUSES = ("DRAFT", "RELEASED", "IN_PROGRESS", "COMPLETED", "CANCELLED")

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "DRAFT": frozenset({"RELEASED", "CANCELLED"}),
    "RELEASED": frozenset({"IN_PROGRESS", "CANCELLED"}),
    "IN_PROGRESS": frozenset({"COMPLETED", "CANCELLED"}),
    "COMPLETED": frozenset(),
    "CANCELLED": frozenset(),
}

STATUS_LABELS = {
    "DRAFT": "Borrador",
    "RELEASED": "Liberada",
    "IN_PROGRESS": "En proceso",
    "COMPLETED": "Completada",
    "CANCELLED": "Cancelada",
}

# Orders that accept new batch links.
LINKABLE_STATUSES = frozenset({"RELEASED", "IN_PROGRESS"})
# Orders that can be deleted.
DELETABLE_STATUSES = frozenset({"DRAFT", "CANCELLED"})
# Final states: only notes may still be edited.
FINAL_STATUSES = frozenset({"COMPLETED", "CANCELLED"})


def allowed_transitions(current: str) -> list[str]:
    return sorted(ALLOWED_TRANSITIONS.get(current, frozenset()))


def can_transition(current: str, new: str) -> bool:
    return new in ALLOWED_TRANSITIONS.get(current, frozenset())


def validate_transition(current: str, new: str) -> None:
    if new not in ORDER_STATUSES:
        raise DomainError(f"Estado no válido: {new}.")
    if not can_transition(current, new):
        raise DomainError(
            f"Transición no permitida: {STATUS_LABELS.get(current, current)} → "
            f"{STATUS_LABELS.get(new, new)}."
        )


def validate_order_update(status: str, fields: Iterable[str]) -> None:
    fields = set(fields)
    if status in FINAL_STATUSES and fields - {"notes"}:
        raise DomainError(
            "La orden está finalizada (completada o cancelada); solo se pueden editar las notas."
        )
    if "recipe_code" in fields and status != "DRAFT":
        raise DomainError("La receta solo se puede cambiar mientras la orden está en borrador.")


def validate_batch_link(order_status: str, order_recipe: str, batch_recipe: str | None) -> None:
    if order_status not in LINKABLE_STATUSES:
        raise DomainError(
            "Solo se pueden vincular lotes a órdenes liberadas o en proceso "
            f"(estado actual: {STATUS_LABELS.get(order_status, order_status)})."
        )
    if batch_recipe != order_recipe:
        raise DomainError(
            f"La receta del lote ({batch_recipe or 'sin receta'}) no coincide con la receta "
            f"de la orden ({order_recipe})."
        )


def compute_metrics(
    target_units: int | None,
    produced: int | None,
    packaged: int | None,
    batch_count: int = 0,
) -> OrderMetrics:
    """Planned vs real: compliance % = produced/target; waste = produced - packaged."""
    produced_i = int(produced or 0)
    packaged_i = int(packaged or 0)
    waste = produced_i - packaged_i
    compliance = (
        round(produced_i / target_units * 100, 2) if target_units and target_units > 0 else None
    )
    waste_pct = round(waste / produced_i * 100, 2) if produced_i > 0 else None
    return OrderMetrics(
        batch_count=int(batch_count or 0),
        produced=produced_i,
        packaged=packaged_i,
        compliance_pct=compliance,
        waste_units=waste,
        waste_pct=waste_pct,
    )


def order_code_prefix(day: date) -> str:
    return f"OP-{day:%Y%m%d}-"


def next_order_code(day: date, existing_codes: Iterable[str]) -> str:
    """Next code 'OP-YYYYMMDD-NNN' for `day`, after the highest existing sequence."""
    prefix = order_code_prefix(day)
    pattern = re.compile(re.escape(prefix) + r"(\d+)$")
    highest = 0
    for code in existing_codes:
        m = pattern.match(code or "")
        if m:
            highest = max(highest, int(m.group(1)))
    return f"{prefix}{highest + 1:03d}"


# --------------------------------------------------------------------------- #
# Database operations
# --------------------------------------------------------------------------- #


def _metrics_subquery():
    return (
        select(
            ProductionOrderBatch.order_id.label("order_id"),
            func.count(Batch.id).label("batch_count"),
            func.coalesce(func.sum(Batch.units_produced), 0).label("produced"),
            func.coalesce(func.sum(Batch.units_packaged), 0).label("packaged"),
        )
        .join(Batch, Batch.id == ProductionOrderBatch.batch_id)
        .group_by(ProductionOrderBatch.order_id)
        .subquery()
    )


def _orders_select() -> Select:
    agg = _metrics_subquery()
    return (
        select(
            ProductionOrder,
            Recipe.name.label("recipe_name"),
            agg.c.batch_count,
            agg.c.produced,
            agg.c.packaged,
        )
        .outerjoin(agg, agg.c.order_id == ProductionOrder.id)
        .outerjoin(Recipe, Recipe.code == ProductionOrder.recipe_code)
    )


def _to_out(order: ProductionOrder, recipe_name, batch_count, produced, packaged) -> dict[str, Any]:
    return {
        "id": order.id,
        "code": order.code,
        "recipe_code": order.recipe_code,
        "recipe_name": recipe_name,
        "target_units": order.target_units,
        "priority": order.priority,
        "status": order.status,
        "due_date": order.due_date,
        "notes": order.notes,
        "created_at": order.created_at,
        "started_at": order.started_at,
        "completed_at": order.completed_at,
        "created_by": order.created_by,
        "allowed_transitions": allowed_transitions(order.status),
        "metrics": compute_metrics(order.target_units, produced, packaged, batch_count),
    }


def list_orders(
    db: Session,
    params: PageParams,
    *,
    status: str | None = None,
    recipe_code: str | None = None,
    q: str | None = None,
    due_from: date | None = None,
    due_to: date | None = None,
) -> tuple[list[OrderOut], int]:
    stmt = _orders_select()
    if status:
        stmt = stmt.where(ProductionOrder.status == status)
    if recipe_code:
        stmt = stmt.where(ProductionOrder.recipe_code == recipe_code)
    if q and q.strip():
        pattern = like_pattern(q)
        stmt = stmt.where(
            or_(
                ProductionOrder.code.ilike(pattern, escape="\\"),
                ProductionOrder.notes.ilike(pattern, escape="\\"),
            )
        )
    if due_from:
        stmt = stmt.where(ProductionOrder.due_date >= due_from)
    if due_to:
        stmt = stmt.where(ProductionOrder.due_date <= due_to)

    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = db.execute(
        stmt.order_by(
            ProductionOrder.priority.desc(),
            ProductionOrder.due_date.asc().nulls_last(),
            ProductionOrder.id.desc(),
        )
        .offset(params.offset)
        .limit(params.page_size)
    ).all()
    return [OrderOut(**_to_out(*row)) for row in rows], total


def _get_order(db: Session, order_id: int, *, for_update: bool = False) -> ProductionOrder:
    stmt = select(ProductionOrder).where(ProductionOrder.id == order_id)
    if for_update:
        stmt = stmt.with_for_update()
    order = db.execute(stmt).scalar_one_or_none()
    if order is None:
        raise NotFoundError(f"Orden de producción {order_id} no encontrada.")
    return order


def get_order_detail(db: Session, order_id: int) -> OrderDetail:
    row = db.execute(_orders_select().where(ProductionOrder.id == order_id)).first()
    if row is None:
        raise NotFoundError(f"Orden de producción {order_id} no encontrada.")
    batches = (
        db.execute(
            select(Batch)
            .join(ProductionOrderBatch, ProductionOrderBatch.batch_id == Batch.id)
            .where(ProductionOrderBatch.order_id == order_id)
            .order_by(Batch.started_at.asc().nulls_last(), Batch.id)
        )
        .scalars()
        .all()
    )
    oee = latest_oee_by_batch(db, [b.id for b in batches])
    batch_out = [
        OrderBatchOut(
            id=b.id,
            recipe=b.recipe,
            route=b.route,
            status=b.status,
            started_at=b.started_at,
            ended_at=b.ended_at,
            target_units=b.target_units,
            units_produced=b.units_produced,
            units_packaged=b.units_packaged,
            oee=(oee.get(b.id) or {}).get("oee"),
        )
        for b in batches
    ]
    return OrderDetail(**_to_out(*row), batches=batch_out)


def _require_recipe(db: Session, recipe_code: str) -> None:
    if db.get(Recipe, recipe_code) is None:
        raise DomainError(f"La receta {recipe_code} no existe.")


def create_order(db: Session, data: OrderCreate, user_email: str, local_today: date) -> int:
    _require_recipe(db, data.recipe_code)
    auto_code = data.code is None
    for _attempt in range(5):
        code = data.code
        if auto_code:
            prefix = order_code_prefix(local_today)
            existing = db.scalars(
                select(ProductionOrder.code).where(ProductionOrder.code.like(prefix + "%"))
            ).all()
            code = next_order_code(local_today, existing)
        order = ProductionOrder(
            code=code,
            recipe_code=data.recipe_code,
            target_units=data.target_units,
            priority=data.priority,
            status="DRAFT",
            due_date=data.due_date,
            notes=data.notes,
            created_by=user_email,
        )
        db.add(order)
        try:
            db.commit()
            return order.id
        except IntegrityError:
            db.rollback()
            if not auto_code:
                raise ConflictError(f"Ya existe una orden con el código {data.code}.") from None
            # Concurrent creation took the same sequence number: retry.
    raise ConflictError("No se pudo generar un código de orden único; intente de nuevo.")


def update_order(db: Session, order_id: int, data: OrderUpdate) -> None:
    order = _get_order(db, order_id, for_update=True)
    fields = data.model_dump(exclude_unset=True)
    # Fields that are NOT NULL in the table cannot be cleared.
    for key in ("recipe_code", "target_units", "priority"):
        if key in fields and fields[key] is None:
            raise DomainError(f"El campo {key} no puede ser nulo.")
    validate_order_update(order.status, fields.keys())
    if "recipe_code" in fields:
        _require_recipe(db, fields["recipe_code"])
    for key, value in fields.items():
        setattr(order, key, value)
    db.commit()


def delete_order(db: Session, order_id: int) -> None:
    order = _get_order(db, order_id, for_update=True)
    if order.status not in DELETABLE_STATUSES:
        raise DomainError("Solo se pueden eliminar órdenes en borrador o canceladas.")
    db.delete(order)
    db.commit()


def change_status(db: Session, order_id: int, new_status: str) -> None:
    order = _get_order(db, order_id, for_update=True)
    validate_transition(order.status, new_status)
    now = datetime.now(timezone.utc)
    if new_status == "IN_PROGRESS" and order.started_at is None:
        order.started_at = now
    if new_status == "COMPLETED":
        order.completed_at = now
    order.status = new_status
    db.commit()


def link_batch(db: Session, order_id: int, batch_id: str) -> None:
    """Link a real SCADA batch to an order (shared by both link endpoints)."""
    order = _get_order(db, order_id, for_update=True)
    batch = db.get(Batch, batch_id)
    if batch is None:
        raise NotFoundError(f"Lote {batch_id} no encontrado.")
    validate_batch_link(order.status, order.recipe_code, batch.recipe)

    existing = db.execute(
        select(ProductionOrder.id, ProductionOrder.code)
        .join(ProductionOrderBatch, ProductionOrderBatch.order_id == ProductionOrder.id)
        .where(ProductionOrderBatch.batch_id == batch_id)
    ).first()
    if existing is not None:
        if existing.id == order.id:
            raise ConflictError(f"El lote {batch_id} ya está vinculado a esta orden.")
        raise ConflictError(f"El lote {batch_id} ya está vinculado a la orden {existing.code}.")

    db.add(ProductionOrderBatch(order_id=order.id, batch_id=batch_id))
    if order.status == "RELEASED":
        order.status = "IN_PROGRESS"
        order.started_at = order.started_at or batch.started_at or datetime.now(timezone.utc)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ConflictError(f"El lote {batch_id} ya está vinculado a otra orden.") from None


def unlink_batch(db: Session, order_id: int, batch_id: str) -> None:
    order = _get_order(db, order_id, for_update=True)
    if order.status in FINAL_STATUSES:
        raise DomainError("No se pueden desvincular lotes de una orden finalizada.")
    link = db.get(ProductionOrderBatch, (order_id, batch_id))
    if link is None:
        raise NotFoundError(f"El lote {batch_id} no está vinculado a la orden {order.code}.")
    db.delete(link)
    db.commit()
