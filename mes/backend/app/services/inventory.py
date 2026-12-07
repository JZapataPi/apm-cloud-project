"""Inventory (light ERP): items, stock movements and BOM consumption.

Stock rules live in the pure functions at the top (unit-tested). Every movement
updates inventory_items.current_stock in the same transaction, locking the item
row with SELECT ... FOR UPDATE.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import Select, and_, func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Batch, InventoryItem, Recipe, RecipeComponent, StockMovement
from app.schemas.common import PageParams, like_pattern
from app.schemas.inventory import (
    ConsumeBatchResult,
    ItemCreate,
    ItemOut,
    ItemUpdate,
    MovementCreate,
    MovementOut,
    MovementResult,
    StockOut,
    StockSummary,
)
from app.services.bom import scale_factor, scaled_qty, to_decimal
from app.services.errors import ConflictError, DomainError, NotFoundError

MOVEMENT_TYPES = ("IN", "OUT", "ADJUST")
MOVEMENT_LABELS = {"IN": "Entrada", "OUT": "Salida", "ADJUST": "Ajuste"}
CATEGORY_LABELS = {
    "materia_prima": "Materia prima",
    "empaque": "Empaque",
    "producto_terminado": "Producto terminado",
}

# --------------------------------------------------------------------------- #
# Pure business rules
# --------------------------------------------------------------------------- #


def movement_delta(movement_type: str, quantity: Any) -> Decimal:
    """Signed stock change for a movement. IN/OUT need quantity > 0; ADJUST != 0."""
    if movement_type not in MOVEMENT_TYPES:
        raise DomainError("Tipo de movimiento no válido. Use IN, OUT o ADJUST.")
    qty = to_decimal(quantity)
    if not qty.is_finite():
        raise DomainError("La cantidad debe ser un número válido.")
    if movement_type == "IN":
        if qty <= 0:
            raise DomainError("La cantidad de una entrada debe ser mayor que cero.")
        return qty
    if movement_type == "OUT":
        if qty <= 0:
            raise DomainError("La cantidad de una salida debe ser mayor que cero.")
        return -qty
    if qty == 0:
        raise DomainError("La cantidad de un ajuste no puede ser cero.")
    return qty


def apply_movement(current_stock: Any, movement_type: str, quantity: Any) -> Decimal:
    """New stock after the movement; rejects results below zero."""
    current = to_decimal(current_stock or 0)
    new_stock = current + movement_delta(movement_type, quantity)
    if new_stock < 0:
        raise DomainError(
            f"Stock insuficiente: el stock actual es {current.normalize():f} y el movimiento "
            f"lo dejaría en {new_stock.normalize():f}."
        )
    return new_stock


def is_low_stock(current_stock: Any, min_stock: Any) -> bool:
    return to_decimal(current_stock or 0) < to_decimal(min_stock or 0)


def stock_value(current_stock: Any, unit_cost: Any) -> Decimal | None:
    if unit_cost is None:
        return None
    return to_decimal(current_stock or 0) * to_decimal(unit_cost)


def finished_goods_sku(recipe_code: str) -> str:
    """Inventory SKU of the finished product of a recipe (YB-200 -> PT-YB-200)."""
    return f"PT-{recipe_code}"


def finished_goods_qty(units_produced: Any, units_packaged: Any) -> Decimal:
    """Units that enter finished-goods stock: the packaged ones, else the produced ones."""
    packaged = to_decimal(units_packaged or 0)
    if packaged > 0:
        return packaged
    return max(to_decimal(units_produced or 0), Decimal("0"))


# --------------------------------------------------------------------------- #
# Database operations
# --------------------------------------------------------------------------- #


def item_out(item: InventoryItem) -> ItemOut:
    return ItemOut(
        id=item.id,
        sku=item.sku,
        name=item.name,
        category=item.category,
        uom=item.uom,
        current_stock=item.current_stock,
        min_stock=item.min_stock,
        unit_cost=item.unit_cost,
        low_stock=is_low_stock(item.current_stock, item.min_stock),
        stock_value=stock_value(item.current_stock, item.unit_cost),
    )


def list_items(
    db: Session,
    params: PageParams,
    *,
    category: str | None = None,
    q: str | None = None,
    low_stock: bool | None = None,
) -> tuple[list[ItemOut], int]:
    stmt = select(InventoryItem)
    if category:
        stmt = stmt.where(InventoryItem.category == category)
    if q and q.strip():
        pattern = like_pattern(q)
        stmt = stmt.where(
            or_(
                InventoryItem.sku.ilike(pattern, escape="\\"),
                InventoryItem.name.ilike(pattern, escape="\\"),
            )
        )
    if low_stock is True:
        stmt = stmt.where(InventoryItem.current_stock < InventoryItem.min_stock)
    elif low_stock is False:
        stmt = stmt.where(InventoryItem.current_stock >= InventoryItem.min_stock)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = db.scalars(
        stmt.order_by(InventoryItem.category, InventoryItem.name)
        .offset(params.offset)
        .limit(params.page_size)
    ).all()
    return [item_out(i) for i in items], total


def get_item(db: Session, item_id: int) -> InventoryItem:
    item = db.get(InventoryItem, item_id)
    if item is None:
        raise NotFoundError(f"Ítem de inventario {item_id} no encontrado.")
    return item


def _sku_taken(db: Session, sku: str, exclude_id: int | None = None) -> bool:
    stmt = select(InventoryItem.id).where(func.lower(InventoryItem.sku) == sku.lower())
    if exclude_id is not None:
        stmt = stmt.where(InventoryItem.id != exclude_id)
    return db.scalar(stmt) is not None


def create_item(db: Session, data: ItemCreate, user_email: str) -> InventoryItem:
    if _sku_taken(db, data.sku):
        raise ConflictError(f"Ya existe un ítem con el SKU {data.sku}.")
    initial = to_decimal(data.current_stock)
    item = InventoryItem(
        sku=data.sku,
        name=data.name,
        category=data.category,
        uom=data.uom,
        current_stock=initial,
        min_stock=to_decimal(data.min_stock),
        unit_cost=to_decimal(data.unit_cost) if data.unit_cost is not None else None,
    )
    db.add(item)
    try:
        db.flush()
        if initial > 0:
            db.add(
                StockMovement(
                    item_id=item.id,
                    type="IN",
                    quantity=initial,
                    reason="Stock inicial",
                    created_by=user_email,
                )
            )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ConflictError(f"Ya existe un ítem con el SKU {data.sku}.") from None
    return item


def update_item(db: Session, item_id: int, data: ItemUpdate) -> InventoryItem:
    item = get_item(db, item_id)
    fields = data.model_dump(exclude_unset=True)
    for key in ("sku", "name", "category", "uom", "min_stock"):
        if key in fields and fields[key] is None:
            raise DomainError(f"El campo {key} no puede ser nulo.")
    if "sku" in fields and _sku_taken(db, fields["sku"], exclude_id=item.id):
        raise ConflictError(f"Ya existe un ítem con el SKU {fields['sku']}.")
    for key, value in fields.items():
        if key in ("min_stock", "unit_cost") and value is not None:
            value = to_decimal(value)
        setattr(item, key, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ConflictError("Ya existe un ítem con ese SKU.") from None
    return item


def _movements_select() -> Select:
    return select(
        StockMovement.id,
        StockMovement.item_id,
        InventoryItem.sku,
        InventoryItem.name.label("item_name"),
        InventoryItem.uom,
        StockMovement.type,
        StockMovement.quantity,
        StockMovement.reason,
        StockMovement.ref,
        StockMovement.created_at,
        StockMovement.created_by,
    ).join(InventoryItem, InventoryItem.id == StockMovement.item_id)


def list_movements(
    db: Session,
    params: PageParams,
    *,
    item_id: int | None = None,
    movement_type: str | None = None,
    ref: str | None = None,
    start=None,
    end=None,
) -> tuple[list[MovementOut], int]:
    stmt = _movements_select()
    if item_id:
        stmt = stmt.where(StockMovement.item_id == item_id)
    if movement_type:
        stmt = stmt.where(StockMovement.type == movement_type)
    if ref:
        stmt = stmt.where(StockMovement.ref == ref)
    if start is not None:
        stmt = stmt.where(StockMovement.created_at >= start)
    if end is not None:
        stmt = stmt.where(StockMovement.created_at < end)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(
        stmt.order_by(StockMovement.created_at.desc(), StockMovement.id.desc())
        .offset(params.offset)
        .limit(params.page_size)
    ).mappings().all()
    return [MovementOut(**r) for r in rows], total


def _locked_item(db: Session, item_id: int) -> InventoryItem:
    item = db.execute(
        select(InventoryItem)
        .where(InventoryItem.id == item_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if item is None:
        raise NotFoundError(f"Ítem de inventario {item_id} no encontrado.")
    return item


def _movement_result(movement: StockMovement, item: InventoryItem) -> MovementResult:
    return MovementResult(
        id=movement.id,
        item_id=item.id,
        sku=item.sku,
        item_name=item.name,
        uom=item.uom,
        type=movement.type,
        quantity=movement.quantity,
        reason=movement.reason,
        ref=movement.ref,
        created_at=movement.created_at,
        created_by=movement.created_by,
        new_stock=item.current_stock,
    )


def create_movement(db: Session, data: MovementCreate, user_email: str) -> MovementResult:
    try:
        item = _locked_item(db, data.item_id)
        quantity = to_decimal(data.quantity)
        item.current_stock = apply_movement(item.current_stock, data.type, quantity)
        movement = StockMovement(
            item_id=item.id,
            type=data.type,
            quantity=quantity,
            reason=data.reason,
            ref=data.ref,
            created_by=user_email,
        )
        db.add(movement)
        db.flush()
        db.refresh(movement)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return _movement_result(movement, item)


def stock_overview(db: Session) -> StockOut:
    items = db.scalars(select(InventoryItem).order_by(InventoryItem.category, InventoryItem.name)).all()
    out = [item_out(i) for i in items]
    by_category: dict[str, int] = {}
    for i in out:
        by_category[i.category] = by_category.get(i.category, 0) + 1
    total_value = sum((to_decimal(i.stock_value) for i in out if i.stock_value is not None), Decimal("0"))
    return StockOut(
        items=out,
        summary=StockSummary(
            total_items=len(out),
            low_stock_count=sum(1 for i in out if i.low_stock),
            total_value=total_value,
            by_category=by_category,
        ),
    )


def bom_lines(db: Session, recipe_code: str) -> list[dict[str, Any]]:
    rows = db.execute(
        select(
            RecipeComponent.item_id,
            InventoryItem.sku,
            InventoryItem.name,
            InventoryItem.uom,
            InventoryItem.category,
            InventoryItem.unit_cost,
            InventoryItem.current_stock,
            RecipeComponent.qty_per_batch,
        )
        .join(InventoryItem, InventoryItem.id == RecipeComponent.item_id)
        .where(RecipeComponent.recipe_code == recipe_code)
        .order_by(InventoryItem.category, InventoryItem.name)
    ).mappings().all()
    return [dict(r) for r in rows]


def batch_consumption_registered(db: Session, batch_id: str) -> bool:
    return (
        db.scalar(
            select(StockMovement.id)
            .where(
                and_(
                    StockMovement.ref == batch_id,
                    StockMovement.type == "OUT",
                    # Only the automatic theoretical BOM consumption counts. A manual
                    # OUT that happens to use the batch id as `ref` must not block it.
                    StockMovement.reason.like("Consumo teórico%"),
                )
            )
            .limit(1)
        )
        is not None
    )


def consume_batch(db: Session, batch_id: str, user_email: str) -> ConsumeBatchResult:
    """Create OUT movements for the theoretical BOM consumption of a finished batch."""
    try:
        # Serialize concurrent consumption requests for the same batch (held until
        # commit/rollback); the SCADA batch row itself is never locked.
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": f"mes-consume:{batch_id}"}
        )
        batch = db.get(Batch, batch_id)
        if batch is None:
            raise NotFoundError(f"Lote {batch_id} no encontrado.")
        if batch.status == "RUNNING":
            raise DomainError("El lote aún está en curso; registre el consumo cuando finalice.")
        if not batch.recipe:
            raise DomainError("El lote no tiene receta asociada.")
        if batch_consumption_registered(db, batch_id):
            raise ConflictError(f"El consumo del lote {batch_id} ya fue registrado.")

        target = batch.target_units
        if not target:
            recipe = db.get(Recipe, batch.recipe)
            target = recipe.target_units if recipe else None
        factor = scale_factor(batch.units_produced, target)
        if factor <= 0:
            raise DomainError("El lote no tiene unidades producidas; no hay consumo que registrar.")

        components = db.execute(
            select(RecipeComponent)
            .where(RecipeComponent.recipe_code == batch.recipe)
            .order_by(RecipeComponent.item_id)
        ).scalars().all()
        if not components:
            raise DomainError(f"La receta {batch.recipe} no tiene lista de materiales (BOM).")

        # Finished-goods item of this recipe (PT-<recipe>), if it exists in inventory.
        finished_id = db.scalar(
            select(InventoryItem.id).where(InventoryItem.sku == finished_goods_sku(batch.recipe))
        )
        lock_ids = [c.item_id for c in components] + ([finished_id] if finished_id else [])

        # Lock items in id order (deterministic) to avoid deadlocks.
        items = {
            i.id: i
            for i in db.execute(
                select(InventoryItem)
                .where(InventoryItem.id.in_(lock_ids))
                .order_by(InventoryItem.id)
                .with_for_update()
                .execution_options(populate_existing=True)
            ).scalars()
        }
        insufficient: list[str] = []
        planned: list[tuple[InventoryItem, Decimal]] = []
        for comp in components:
            item = items[comp.item_id]
            qty = scaled_qty(comp.qty_per_batch, factor)
            if qty <= 0:
                continue
            if to_decimal(item.current_stock) - qty < 0:
                insufficient.append(
                    f"{item.name} (requiere {qty.normalize():f} {item.uom}, "
                    f"disponible {to_decimal(item.current_stock).normalize():f})"
                )
            planned.append((item, qty))
        if insufficient:
            raise DomainError("Stock insuficiente para: " + "; ".join(insufficient) + ".")

        movements: list[tuple[StockMovement, InventoryItem]] = []
        for item, qty in planned:
            item.current_stock = apply_movement(item.current_stock, "OUT", qty)
            m = StockMovement(
                item_id=item.id,
                type="OUT",
                quantity=qty,
                reason=f"Consumo teórico lote {batch_id}",
                ref=batch_id,
                created_by=user_email,
            )
            db.add(m)
            movements.append((m, item))
        # Production receipt: the packaged units enter finished-goods stock, so the
        # sales module can dispatch them.
        finished_qty = finished_goods_qty(batch.units_produced, batch.units_packaged)
        if finished_id and finished_qty > 0:
            item = items[finished_id]
            item.current_stock = apply_movement(item.current_stock, "IN", finished_qty)
            m = StockMovement(
                item_id=item.id,
                type="IN",
                quantity=finished_qty,
                reason=f"Producción lote {batch_id}",
                ref=batch_id,
                created_by=user_email,
            )
            db.add(m)
            movements.append((m, item))
        db.flush()
        for m, _ in movements:
            db.refresh(m)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return ConsumeBatchResult(
        batch_id=batch_id,
        recipe_code=batch.recipe,
        factor=float(factor),
        movements=[_movement_result(m, item) for m, item in movements],
    )
