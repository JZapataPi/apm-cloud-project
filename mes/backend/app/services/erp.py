"""Light ERP: suppliers, purchase orders, raw-milk reception, customers and sales orders.

Business rules are the pure functions at the top (unit-tested without a database).
Every stock change reuses the inventory rules (`apply_movement`) and writes a
StockMovement whose `ref` is the document code, so the inventory history shows
where each entry or exit came from.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_CEILING, Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    Customer,
    InventoryItem,
    MilkReception,
    PurchaseOrder,
    PurchaseOrderLine,
    SalesOrder,
    SalesOrderLine,
    StockMovement,
    Supplier,
)
from app.schemas.common import PageParams, like_pattern
from app.schemas.erp import (
    CustomerIn,
    ErpSummary,
    LineOut,
    MilkReceptionCreate,
    MilkReceptionOut,
    PurchaseOrderCreate,
    PurchaseOrderDetail,
    PurchaseOrderOut,
    PurchaseSuggestionLine,
    SalesOrderCreate,
    SalesOrderDetail,
    SalesOrderOut,
    SupplierIn,
)
from app.services.bom import to_decimal
from app.services.errors import ConflictError, DomainError, NotFoundError
from app.services.inventory import apply_movement

MILK_SKU = "MP-LECHE"

# Raw-milk acceptance at the reception platform. Reference: Decreto 616 de 2006
# (Colombia): acidity 0.13-0.17 % lactic acid (13-17 °Th), density 1.030-1.033 g/mL,
# fat >= 3.0 %, no antibiotic residues; cold chain at 4 ± 2 °C.
MILK_LIMITS: dict[str, Any] = {
    "temperature_max": Decimal("6"),
    "acidity_min": Decimal("13"),
    "acidity_max": Decimal("17"),
    "fat_min": Decimal("3.0"),
    "density_min": Decimal("1.030"),
    "density_max": Decimal("1.033"),
}

PURCHASE_TRANSITIONS: dict[str, frozenset[str]] = {
    "DRAFT": frozenset({"SENT", "CANCELLED"}),
    "SENT": frozenset({"RECEIVED", "CANCELLED"}),
    "RECEIVED": frozenset(),
    "CANCELLED": frozenset(),
}

SALES_TRANSITIONS: dict[str, frozenset[str]] = {
    "PENDING": frozenset({"DISPATCHED", "CANCELLED"}),
    "DISPATCHED": frozenset(),
    "CANCELLED": frozenset(),
}

PURCHASE_LABELS = {"DRAFT": "Borrador", "SENT": "Enviada", "RECEIVED": "Recibida", "CANCELLED": "Cancelada"}
SALES_LABELS = {"PENDING": "Pendiente", "DISPATCHED": "Despachado", "CANCELLED": "Cancelado"}

# --------------------------------------------------------------------------- #
# Pure business rules
# --------------------------------------------------------------------------- #


def evaluate_milk(
    temperature: Any,
    acidity_th: Any,
    antibiotics: bool,
    fat_pct: Any = None,
    density: Any = None,
) -> tuple[str, list[str]]:
    """Return ('ACEPTADA' | 'RECHAZADA', reasons) for a raw-milk reception."""
    reasons: list[str] = []
    t = to_decimal(temperature)
    a = to_decimal(acidity_th)
    if antibiotics:
        reasons.append("prueba de antibióticos positiva")
    if t > MILK_LIMITS["temperature_max"]:
        reasons.append(f"temperatura {t.normalize():f} °C mayor que {MILK_LIMITS['temperature_max']} °C")
    if a < MILK_LIMITS["acidity_min"] or a > MILK_LIMITS["acidity_max"]:
        reasons.append(
            f"acidez {a.normalize():f} °Th fuera de {MILK_LIMITS['acidity_min']}–{MILK_LIMITS['acidity_max']} °Th"
        )
    if fat_pct is not None and to_decimal(fat_pct) < MILK_LIMITS["fat_min"]:
        reasons.append(f"grasa {to_decimal(fat_pct).normalize():f} % menor que {MILK_LIMITS['fat_min']} %")
    if density is not None:
        d = to_decimal(density)
        if d < MILK_LIMITS["density_min"] or d > MILK_LIMITS["density_max"]:
            reasons.append(
                f"densidad {d.normalize():f} g/mL fuera de {MILK_LIMITS['density_min']}–{MILK_LIMITS['density_max']}"
            )
    return ("RECHAZADA" if reasons else "ACEPTADA"), reasons


def suggested_purchase_qty(current_stock: Any, min_stock: Any, uom: str) -> Decimal:
    """Quantity to bring an item below its minimum back to twice the minimum."""
    current = to_decimal(current_stock or 0)
    minimum = to_decimal(min_stock or 0)
    if minimum <= 0 or current >= minimum:
        return Decimal("0")
    qty = minimum * 2 - current
    if uom.lower() in ("und", "un", "unidad", "unidades"):
        return qty.to_integral_value(rounding=ROUND_CEILING)
    return qty.quantize(Decimal("0.01"), rounding=ROUND_CEILING)


def validate_transition(transitions: dict[str, frozenset[str]], labels: dict[str, str], current: str, new: str) -> None:
    if new == current:
        raise DomainError(f"El documento ya está en estado {labels.get(new, new)}.")
    if new not in transitions.get(current, frozenset()):
        raise DomainError(
            f"No se puede pasar de {labels.get(current, current)} a {labels.get(new, new)}."
        )


def next_code(prefix: str, day: date, existing_codes: Iterable[str]) -> str:
    """Next code '<prefix>-YYYYMMDD-NNN' for `day`, after the highest existing sequence."""
    head = f"{prefix}-{day:%Y%m%d}-"
    pattern = re.compile(re.escape(head) + r"(\d+)$")
    highest = 0
    for code in existing_codes:
        m = pattern.match(code or "")
        if m:
            highest = max(highest, int(m.group(1)))
    return f"{head}{highest + 1:03d}"


def lines_total(lines: Sequence[tuple[Any, Any]]) -> Decimal | None:
    """Sum of quantity × unit value; None if no line has a value."""
    total = Decimal("0")
    priced = False
    for qty, value in lines:
        if value is None:
            continue
        priced = True
        total += to_decimal(qty) * to_decimal(value)
    return total if priced else None


def merge_lines(lines: Iterable[Any]) -> dict[int, tuple[Decimal, Decimal | None]]:
    """Group repeated items in a document (quantities add up, last price wins)."""
    merged: dict[int, tuple[Decimal, Decimal | None]] = {}
    for line in lines:
        value = getattr(line, "unit_cost", None)
        if value is None:
            value = getattr(line, "unit_price", None)
        qty = to_decimal(line.quantity)
        prev_qty = merged.get(line.item_id, (Decimal("0"), None))[0]
        merged[line.item_id] = (prev_qty + qty, to_decimal(value) if value is not None else None)
    return merged


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _new_code(db: Session, model, prefix: str, local_today: date) -> str:
    head = f"{prefix}-{local_today:%Y%m%d}-"
    existing = db.scalars(select(model.code).where(model.code.like(head + "%"))).all()
    return next_code(prefix, local_today, existing)


def _lock_items(db: Session, item_ids: Iterable[int]) -> dict[int, InventoryItem]:
    ids = sorted(set(item_ids))
    items = {
        i.id: i
        for i in db.execute(
            select(InventoryItem)
            .where(InventoryItem.id.in_(ids))
            .order_by(InventoryItem.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).scalars()
    }
    missing = [str(i) for i in ids if i not in items]
    if missing:
        raise NotFoundError(f"Ítems de inventario no encontrados: {', '.join(missing)}.")
    return items


def _line_rows(db: Session, line_model, order_id: int, value_col) -> list[LineOut]:
    rows = db.execute(
        select(
            line_model.item_id,
            InventoryItem.sku,
            InventoryItem.name.label("item_name"),
            InventoryItem.uom,
            line_model.quantity,
            value_col.label("unit_value"),
            InventoryItem.current_stock,
        )
        .join(InventoryItem, InventoryItem.id == line_model.item_id)
        .where(line_model.order_id == order_id)
        .order_by(InventoryItem.sku)
    ).mappings().all()
    out = []
    for r in rows:
        subtotal = (
            to_decimal(r["quantity"]) * to_decimal(r["unit_value"]) if r["unit_value"] is not None else None
        )
        out.append(LineOut(**r, subtotal=subtotal))
    return out


def _totals(line_model, value_col) -> Any:
    return (
        select(
            line_model.order_id.label("oid"),
            func.count().label("line_count"),
            func.sum(line_model.quantity * value_col).label("total"),
        )
        .group_by(line_model.order_id)
        .subquery()
    )


# --------------------------------------------------------------------------- #
# Suppliers and customers
# --------------------------------------------------------------------------- #


def list_suppliers(db: Session, *, kind: str | None = None, active_only: bool = False) -> list[Supplier]:
    stmt = select(Supplier)
    if kind:
        stmt = stmt.where(Supplier.kind == kind)
    if active_only:
        stmt = stmt.where(Supplier.is_active.is_(True))
    return list(db.scalars(stmt.order_by(Supplier.name)).all())


def save_supplier(db: Session, data: SupplierIn, supplier_id: int | None = None) -> Supplier:
    if supplier_id is None:
        supplier = Supplier(**data.model_dump())
        db.add(supplier)
    else:
        supplier = db.get(Supplier, supplier_id)
        if supplier is None:
            raise NotFoundError(f"Proveedor {supplier_id} no encontrado.")
        for k, v in data.model_dump().items():
            setattr(supplier, k, v)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ConflictError(f"Ya existe un proveedor llamado {data.name}.") from None
    return supplier


def list_customers(db: Session, *, active_only: bool = False) -> list[Customer]:
    stmt = select(Customer)
    if active_only:
        stmt = stmt.where(Customer.is_active.is_(True))
    return list(db.scalars(stmt.order_by(Customer.name)).all())


def save_customer(db: Session, data: CustomerIn, customer_id: int | None = None) -> Customer:
    if customer_id is None:
        customer = Customer(**data.model_dump())
        db.add(customer)
    else:
        customer = db.get(Customer, customer_id)
        if customer is None:
            raise NotFoundError(f"Cliente {customer_id} no encontrado.")
        for k, v in data.model_dump().items():
            setattr(customer, k, v)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ConflictError(f"Ya existe un cliente llamado {data.name}.") from None
    return customer


# --------------------------------------------------------------------------- #
# Purchase orders
# --------------------------------------------------------------------------- #


def _purchase_select():
    totals = _totals(PurchaseOrderLine, PurchaseOrderLine.unit_cost)
    return select(
        PurchaseOrder,
        Supplier.name.label("supplier_name"),
        func.coalesce(totals.c.line_count, 0).label("line_count"),
        totals.c.total,
    ).join(Supplier, Supplier.id == PurchaseOrder.supplier_id).outerjoin(
        totals, totals.c.oid == PurchaseOrder.id
    )


def _purchase_out(order: PurchaseOrder, supplier_name: str, line_count: int, total: Any) -> PurchaseOrderOut:
    return PurchaseOrderOut(
        id=order.id,
        code=order.code,
        supplier_id=order.supplier_id,
        supplier_name=supplier_name,
        status=order.status,
        expected_date=order.expected_date,
        notes=order.notes,
        created_at=order.created_at,
        received_at=order.received_at,
        created_by=order.created_by,
        line_count=line_count,
        total=total,
    )


def list_purchase_orders(
    db: Session, params: PageParams, *, status: str | None = None, q: str | None = None
) -> tuple[list[PurchaseOrderOut], int]:
    stmt = _purchase_select()
    if status:
        stmt = stmt.where(PurchaseOrder.status == status)
    if q and q.strip():
        pattern = like_pattern(q)
        stmt = stmt.where(
            PurchaseOrder.code.ilike(pattern, escape="\\") | Supplier.name.ilike(pattern, escape="\\")
        )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(
        stmt.order_by(PurchaseOrder.created_at.desc(), PurchaseOrder.id.desc())
        .offset(params.offset)
        .limit(params.page_size)
    ).all()
    return [_purchase_out(*r) for r in rows], total


def get_purchase_order(db: Session, order_id: int) -> PurchaseOrderDetail:
    row = db.execute(_purchase_select().where(PurchaseOrder.id == order_id)).first()
    if row is None:
        raise NotFoundError(f"Orden de compra {order_id} no encontrada.")
    base = _purchase_out(*row)
    return PurchaseOrderDetail(
        **base.model_dump(),
        lines=_line_rows(db, PurchaseOrderLine, order_id, PurchaseOrderLine.unit_cost),
        allowed_transitions=sorted(PURCHASE_TRANSITIONS.get(base.status, frozenset())),
    )


def create_purchase_order(db: Session, data: PurchaseOrderCreate, user_email: str, local_today: date) -> int:
    supplier = db.get(Supplier, data.supplier_id)
    if supplier is None:
        raise NotFoundError(f"Proveedor {data.supplier_id} no encontrado.")
    merged = merge_lines(data.lines)
    known = set(db.scalars(select(InventoryItem.id).where(InventoryItem.id.in_(merged))).all())
    missing = [str(i) for i in merged if i not in known]
    if missing:
        raise NotFoundError(f"Ítems de inventario no encontrados: {', '.join(missing)}.")
    for _attempt in range(5):
        order = PurchaseOrder(
            code=_new_code(db, PurchaseOrder, "OC", local_today),
            supplier_id=supplier.id,
            status="DRAFT",
            expected_date=data.expected_date,
            notes=data.notes,
            created_by=user_email,
        )
        db.add(order)
        try:
            db.flush()
            for item_id, (qty, cost) in merged.items():
                db.add(PurchaseOrderLine(order_id=order.id, item_id=item_id, quantity=qty, unit_cost=cost))
            db.commit()
            return order.id
        except IntegrityError:
            db.rollback()
    raise ConflictError("No se pudo generar un código de orden de compra único; intente de nuevo.")


def change_purchase_status(db: Session, order_id: int, new_status: str, user_email: str) -> None:
    """Receiving an order adds every line to stock (IN, ref = order code)."""
    try:
        order = db.execute(
            select(PurchaseOrder).where(PurchaseOrder.id == order_id).with_for_update()
        ).scalar_one_or_none()
        if order is None:
            raise NotFoundError(f"Orden de compra {order_id} no encontrada.")
        validate_transition(PURCHASE_TRANSITIONS, PURCHASE_LABELS, order.status, new_status)
        if new_status == "RECEIVED":
            lines = db.scalars(select(PurchaseOrderLine).where(PurchaseOrderLine.order_id == order.id)).all()
            items = _lock_items(db, [ln.item_id for ln in lines])
            for ln in lines:
                item = items[ln.item_id]
                item.current_stock = apply_movement(item.current_stock, "IN", ln.quantity)
                if ln.unit_cost is not None:
                    item.unit_cost = ln.unit_cost
                db.add(
                    StockMovement(
                        item_id=item.id,
                        type="IN",
                        quantity=ln.quantity,
                        reason=f"Recepción orden de compra {order.code}",
                        ref=order.code,
                        created_by=user_email,
                    )
                )
            order.received_at = datetime.now(timezone.utc)
        order.status = new_status
        db.commit()
    except Exception:
        db.rollback()
        raise


def purchase_suggestions(db: Session) -> list[PurchaseSuggestionLine]:
    items = db.scalars(
        select(InventoryItem)
        .where(InventoryItem.current_stock < InventoryItem.min_stock)
        .order_by(InventoryItem.category, InventoryItem.name)
    ).all()
    out = []
    for i in items:
        qty = suggested_purchase_qty(i.current_stock, i.min_stock, i.uom)
        if qty > 0:
            out.append(
                PurchaseSuggestionLine(
                    item_id=i.id,
                    sku=i.sku,
                    item_name=i.name,
                    uom=i.uom,
                    category=i.category,
                    current_stock=i.current_stock,
                    min_stock=i.min_stock,
                    suggested_qty=qty,
                    unit_cost=i.unit_cost,
                )
            )
    return out


# --------------------------------------------------------------------------- #
# Raw-milk reception
# --------------------------------------------------------------------------- #


def _milk_out(r: MilkReception, supplier_name: str) -> MilkReceptionOut:
    return MilkReceptionOut(
        id=r.id,
        code=r.code,
        supplier_id=r.supplier_id,
        supplier_name=supplier_name,
        received_at=r.received_at,
        liters=r.liters,
        temperature=r.temperature,
        acidity_th=r.acidity_th,
        fat_pct=r.fat_pct,
        density=r.density,
        antibiotics=r.antibiotics,
        result=r.result,
        reasons=r.reasons,
        notes=r.notes,
        created_by=r.created_by,
    )


def list_milk_receptions(
    db: Session, params: PageParams, *, result: str | None = None, supplier_id: int | None = None
) -> tuple[list[MilkReceptionOut], int]:
    stmt = select(MilkReception, Supplier.name).join(Supplier, Supplier.id == MilkReception.supplier_id)
    if result:
        stmt = stmt.where(MilkReception.result == result)
    if supplier_id:
        stmt = stmt.where(MilkReception.supplier_id == supplier_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(
        stmt.order_by(MilkReception.received_at.desc(), MilkReception.id.desc())
        .offset(params.offset)
        .limit(params.page_size)
    ).all()
    return [_milk_out(r, name) for r, name in rows], total


def create_milk_reception(
    db: Session, data: MilkReceptionCreate, user_email: str, local_today: date
) -> MilkReceptionOut:
    """Evaluate the platform tests; an accepted reception adds the liters to MP-LECHE."""
    try:
        supplier = db.get(Supplier, data.supplier_id)
        if supplier is None:
            raise NotFoundError(f"Proveedor {data.supplier_id} no encontrado.")
        if supplier.kind != "leche":
            raise DomainError(f"{supplier.name} no es un proveedor de leche.")
        result, reasons = evaluate_milk(
            data.temperature, data.acidity_th, data.antibiotics, data.fat_pct, data.density
        )
        reception = MilkReception(
            code=_new_code(db, MilkReception, "RL", local_today),
            supplier_id=supplier.id,
            liters=to_decimal(data.liters),
            temperature=to_decimal(data.temperature),
            acidity_th=to_decimal(data.acidity_th),
            fat_pct=to_decimal(data.fat_pct) if data.fat_pct is not None else None,
            density=to_decimal(data.density) if data.density is not None else None,
            antibiotics=data.antibiotics,
            result=result,
            reasons="; ".join(reasons) or None,
            notes=data.notes,
            created_by=user_email,
        )
        db.add(reception)
        db.flush()
        if result == "ACEPTADA":
            milk = db.execute(
                select(InventoryItem).where(InventoryItem.sku == MILK_SKU).with_for_update()
            ).scalar_one_or_none()
            if milk is None:
                raise DomainError(f"No existe el ítem {MILK_SKU} en el inventario.")
            milk.current_stock = apply_movement(milk.current_stock, "IN", reception.liters)
            db.add(
                StockMovement(
                    item_id=milk.id,
                    type="IN",
                    quantity=reception.liters,
                    reason=f"Recepción de leche {reception.code} ({supplier.name})",
                    ref=reception.code,
                    created_by=user_email,
                )
            )
        db.flush()
        db.refresh(reception)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ConflictError("Otra recepción tomó el mismo código; intente de nuevo.") from None
    except Exception:
        db.rollback()
        raise
    return _milk_out(reception, supplier.name)


# --------------------------------------------------------------------------- #
# Sales orders
# --------------------------------------------------------------------------- #


def _sales_select():
    totals = _totals(SalesOrderLine, SalesOrderLine.unit_price)
    return select(
        SalesOrder,
        Customer.name.label("customer_name"),
        func.coalesce(totals.c.line_count, 0).label("line_count"),
        totals.c.total,
    ).join(Customer, Customer.id == SalesOrder.customer_id).outerjoin(
        totals, totals.c.oid == SalesOrder.id
    )


def _sales_out(order: SalesOrder, customer_name: str, line_count: int, total: Any) -> SalesOrderOut:
    return SalesOrderOut(
        id=order.id,
        code=order.code,
        customer_id=order.customer_id,
        customer_name=customer_name,
        status=order.status,
        due_date=order.due_date,
        notes=order.notes,
        created_at=order.created_at,
        dispatched_at=order.dispatched_at,
        created_by=order.created_by,
        line_count=line_count,
        total=total,
    )


def list_sales_orders(
    db: Session, params: PageParams, *, status: str | None = None, q: str | None = None
) -> tuple[list[SalesOrderOut], int]:
    stmt = _sales_select()
    if status:
        stmt = stmt.where(SalesOrder.status == status)
    if q and q.strip():
        pattern = like_pattern(q)
        stmt = stmt.where(SalesOrder.code.ilike(pattern, escape="\\") | Customer.name.ilike(pattern, escape="\\"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(
        stmt.order_by(SalesOrder.created_at.desc(), SalesOrder.id.desc())
        .offset(params.offset)
        .limit(params.page_size)
    ).all()
    return [_sales_out(*r) for r in rows], total


def dispatch_shortages(lines: Iterable[LineOut]) -> list[str]:
    return [
        f"{ln.item_name}: pedido {to_decimal(ln.quantity).normalize():f} {ln.uom}, "
        f"disponible {to_decimal(ln.current_stock).normalize():f}"
        for ln in lines
        if to_decimal(ln.current_stock) < to_decimal(ln.quantity)
    ]


def get_sales_order(db: Session, order_id: int) -> SalesOrderDetail:
    row = db.execute(_sales_select().where(SalesOrder.id == order_id)).first()
    if row is None:
        raise NotFoundError(f"Pedido {order_id} no encontrado.")
    base = _sales_out(*row)
    lines = _line_rows(db, SalesOrderLine, order_id, SalesOrderLine.unit_price)
    missing = dispatch_shortages(lines) if base.status == "PENDING" else []
    return SalesOrderDetail(
        **base.model_dump(),
        lines=lines,
        can_dispatch=base.status == "PENDING" and not missing,
        missing=missing,
    )


def create_sales_order(db: Session, data: SalesOrderCreate, user_email: str, local_today: date) -> int:
    customer = db.get(Customer, data.customer_id)
    if customer is None:
        raise NotFoundError(f"Cliente {data.customer_id} no encontrado.")
    merged = merge_lines(data.lines)
    items = {
        i.id: i for i in db.scalars(select(InventoryItem).where(InventoryItem.id.in_(merged))).all()
    }
    missing = [str(i) for i in merged if i not in items]
    if missing:
        raise NotFoundError(f"Ítems de inventario no encontrados: {', '.join(missing)}.")
    not_finished = [items[i].name for i in merged if items[i].category != "producto_terminado"]
    if not_finished:
        raise DomainError("Solo se venden productos terminados: " + ", ".join(not_finished) + ".")
    for _attempt in range(5):
        order = SalesOrder(
            code=_new_code(db, SalesOrder, "PV", local_today),
            customer_id=customer.id,
            status="PENDING",
            due_date=data.due_date,
            notes=data.notes,
            created_by=user_email,
        )
        db.add(order)
        try:
            db.flush()
            for item_id, (qty, price) in merged.items():
                db.add(SalesOrderLine(order_id=order.id, item_id=item_id, quantity=qty, unit_price=price))
            db.commit()
            return order.id
        except IntegrityError:
            db.rollback()
    raise ConflictError("No se pudo generar un código de pedido único; intente de nuevo.")


def change_sales_status(db: Session, order_id: int, new_status: str, user_email: str) -> None:
    """Dispatching takes every line out of finished-goods stock (OUT, ref = order code)."""
    try:
        order = db.execute(
            select(SalesOrder).where(SalesOrder.id == order_id).with_for_update()
        ).scalar_one_or_none()
        if order is None:
            raise NotFoundError(f"Pedido {order_id} no encontrado.")
        validate_transition(SALES_TRANSITIONS, SALES_LABELS, order.status, new_status)
        if new_status == "DISPATCHED":
            lines = db.scalars(select(SalesOrderLine).where(SalesOrderLine.order_id == order.id)).all()
            items = _lock_items(db, [ln.item_id for ln in lines])
            short = [
                f"{items[ln.item_id].name} (pedido {to_decimal(ln.quantity).normalize():f}, "
                f"disponible {to_decimal(items[ln.item_id].current_stock).normalize():f})"
                for ln in lines
                if to_decimal(items[ln.item_id].current_stock) < to_decimal(ln.quantity)
            ]
            if short:
                raise DomainError("Stock insuficiente para despachar: " + "; ".join(short) + ".")
            for ln in lines:
                item = items[ln.item_id]
                item.current_stock = apply_movement(item.current_stock, "OUT", ln.quantity)
                db.add(
                    StockMovement(
                        item_id=item.id,
                        type="OUT",
                        quantity=ln.quantity,
                        reason=f"Despacho pedido {order.code}",
                        ref=order.code,
                        created_by=user_email,
                    )
                )
            order.dispatched_at = datetime.now(timezone.utc)
        order.status = new_status
        db.commit()
    except Exception:
        db.rollback()
        raise


# --------------------------------------------------------------------------- #
# Summary
# --------------------------------------------------------------------------- #


def summary(db: Session) -> ErpSummary:
    since = datetime.now(timezone.utc) - timedelta(days=7)
    return ErpSummary(
        open_purchase_orders=db.scalar(
            select(func.count()).where(PurchaseOrder.status.in_(("DRAFT", "SENT")))
        )
        or 0,
        pending_sales_orders=db.scalar(select(func.count()).where(SalesOrder.status == "PENDING")) or 0,
        milk_liters_7d=db.scalar(
            select(func.coalesce(func.sum(MilkReception.liters), 0)).where(
                MilkReception.received_at >= since, MilkReception.result == "ACEPTADA"
            )
        )
        or 0,
        milk_rejected_7d=db.scalar(
            select(func.count()).where(
                MilkReception.received_at >= since, MilkReception.result == "RECHAZADA"
            )
        )
        or 0,
        low_stock_items=db.scalar(
            select(func.count()).where(InventoryItem.current_stock < InventoryItem.min_stock)
        )
        or 0,
    )
