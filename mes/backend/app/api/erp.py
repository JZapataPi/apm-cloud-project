"""ERP endpoints: purchasing (suppliers, purchase orders, raw-milk reception) and sales."""

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import CurrentUser, DbSession, OperatorUser, Pagination, SettingsDep, require_roles
from app.models import User
from app.schemas.common import Page
from app.schemas.erp import (
    CustomerIn,
    CustomerOut,
    ErpSummary,
    MilkReceptionCreate,
    MilkReceptionOut,
    MilkResult,
    PurchaseOrderCreate,
    PurchaseOrderDetail,
    PurchaseOrderOut,
    PurchaseStatus,
    PurchaseStatusIn,
    PurchaseSuggestionLine,
    SalesOrderCreate,
    SalesOrderDetail,
    SalesOrderOut,
    SalesStatus,
    SalesStatusIn,
    SupplierIn,
    SupplierKind,
    SupplierOut,
)
from app.services import erp as service

purchasing = APIRouter(prefix="/api/purchasing", tags=["Compras"])
sales = APIRouter(prefix="/api/sales", tags=["Ventas"])
erp = APIRouter(prefix="/api/erp", tags=["Compras"])

# Milk reception is done at the platform by operators and checked by quality.
ReceptionUser = Annotated[User, Depends(require_roles("operador", "calidad"))]


@erp.get("/summary", response_model=ErpSummary, summary="Resumen de compras, leche y ventas")
def erp_summary(db: DbSession, _user: CurrentUser) -> ErpSummary:
    return service.summary(db)


# ---- suppliers -------------------------------------------------------------


@purchasing.get("/suppliers", response_model=list[SupplierOut], summary="Listar proveedores")
def list_suppliers(
    db: DbSession,
    _user: CurrentUser,
    kind: SupplierKind | None = None,
    active_only: bool = False,
) -> list[SupplierOut]:
    return [SupplierOut.model_validate(s) for s in service.list_suppliers(db, kind=kind, active_only=active_only)]


@purchasing.post(
    "/suppliers", response_model=SupplierOut, status_code=status.HTTP_201_CREATED, summary="Crear proveedor"
)
def create_supplier(body: SupplierIn, db: DbSession, _user: OperatorUser) -> SupplierOut:
    return SupplierOut.model_validate(service.save_supplier(db, body))


@purchasing.put("/suppliers/{supplier_id}", response_model=SupplierOut, summary="Editar proveedor")
def update_supplier(supplier_id: int, body: SupplierIn, db: DbSession, _user: OperatorUser) -> SupplierOut:
    return SupplierOut.model_validate(service.save_supplier(db, body, supplier_id))


# ---- purchase orders -------------------------------------------------------


@purchasing.get("/orders", response_model=Page[PurchaseOrderOut], summary="Listar órdenes de compra")
def list_purchase_orders(
    db: DbSession,
    page: Pagination,
    _user: CurrentUser,
    status_: Annotated[PurchaseStatus | None, Query(alias="status")] = None,
    q: Annotated[str | None, Query(max_length=100, description="Código o proveedor")] = None,
) -> Page[PurchaseOrderOut]:
    items, total = service.list_purchase_orders(db, page, status=status_, q=q)
    return Page[PurchaseOrderOut](items=items, total=total, page=page.page, page_size=page.page_size)


@purchasing.get(
    "/suggestions",
    response_model=list[PurchaseSuggestionLine],
    summary="Sugerencia de compra (ítems bajo el mínimo)",
)
def suggestions(db: DbSession, _user: CurrentUser) -> list[PurchaseSuggestionLine]:
    """Cantidad sugerida = 2 × mínimo − stock actual, para cada ítem bajo su mínimo."""
    return service.purchase_suggestions(db)


@purchasing.post(
    "/orders",
    response_model=PurchaseOrderDetail,
    status_code=status.HTTP_201_CREATED,
    summary="Crear orden de compra (borrador)",
)
def create_purchase_order(
    body: PurchaseOrderCreate, db: DbSession, settings: SettingsDep, user: OperatorUser
) -> PurchaseOrderDetail:
    order_id = service.create_purchase_order(db, body, user.email, datetime.now(settings.tz).date())
    return service.get_purchase_order(db, order_id)


@purchasing.get("/orders/{order_id}", response_model=PurchaseOrderDetail, summary="Detalle de orden de compra")
def get_purchase_order(order_id: int, db: DbSession, _user: CurrentUser) -> PurchaseOrderDetail:
    return service.get_purchase_order(db, order_id)


@purchasing.patch(
    "/orders/{order_id}/status", response_model=PurchaseOrderDetail, summary="Cambiar estado de la orden de compra"
)
def change_purchase_status(
    order_id: int, body: PurchaseStatusIn, db: DbSession, user: OperatorUser
) -> PurchaseOrderDetail:
    """DRAFT → SENT → RECEIVED; CANCELLED desde DRAFT o SENT. Al recibir, cada línea entra
    al inventario (movimiento IN con ref = código de la orden)."""
    service.change_purchase_status(db, order_id, body.status, user.email)
    return service.get_purchase_order(db, order_id)


# ---- raw-milk reception ----------------------------------------------------


@purchasing.get("/milk/limits", summary="Criterios de aceptación de leche cruda")
def milk_limits(_user: CurrentUser) -> dict[str, Any]:
    return {k: float(v) for k, v in service.MILK_LIMITS.items()}


@purchasing.get("/milk", response_model=Page[MilkReceptionOut], summary="Listar recepciones de leche")
def list_milk(
    db: DbSession,
    page: Pagination,
    _user: CurrentUser,
    result: MilkResult | None = None,
    supplier_id: int | None = None,
) -> Page[MilkReceptionOut]:
    items, total = service.list_milk_receptions(db, page, result=result, supplier_id=supplier_id)
    return Page[MilkReceptionOut](items=items, total=total, page=page.page, page_size=page.page_size)


@purchasing.post(
    "/milk",
    response_model=MilkReceptionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar recepción de leche cruda",
)
def create_milk(
    body: MilkReceptionCreate, db: DbSession, settings: SettingsDep, user: ReceptionUser
) -> MilkReceptionOut:
    """Evalúa temperatura, acidez, grasa, densidad y antibióticos. Si se acepta, los litros
    entran a MP-LECHE (movimiento IN con ref = código de la recepción)."""
    return service.create_milk_reception(db, body, user.email, datetime.now(settings.tz).date())


# ---- customers -------------------------------------------------------------


@sales.get("/customers", response_model=list[CustomerOut], summary="Listar clientes")
def list_customers(db: DbSession, _user: CurrentUser, active_only: bool = False) -> list[CustomerOut]:
    return [CustomerOut.model_validate(c) for c in service.list_customers(db, active_only=active_only)]


@sales.post(
    "/customers", response_model=CustomerOut, status_code=status.HTTP_201_CREATED, summary="Crear cliente"
)
def create_customer(body: CustomerIn, db: DbSession, _user: OperatorUser) -> CustomerOut:
    return CustomerOut.model_validate(service.save_customer(db, body))


@sales.put("/customers/{customer_id}", response_model=CustomerOut, summary="Editar cliente")
def update_customer(customer_id: int, body: CustomerIn, db: DbSession, _user: OperatorUser) -> CustomerOut:
    return CustomerOut.model_validate(service.save_customer(db, body, customer_id))


# ---- sales orders ----------------------------------------------------------


@sales.get("/orders", response_model=Page[SalesOrderOut], summary="Listar pedidos de venta")
def list_sales_orders(
    db: DbSession,
    page: Pagination,
    _user: CurrentUser,
    status_: Annotated[SalesStatus | None, Query(alias="status")] = None,
    q: Annotated[str | None, Query(max_length=100, description="Código o cliente")] = None,
) -> Page[SalesOrderOut]:
    items, total = service.list_sales_orders(db, page, status=status_, q=q)
    return Page[SalesOrderOut](items=items, total=total, page=page.page, page_size=page.page_size)


@sales.post(
    "/orders", response_model=SalesOrderDetail, status_code=status.HTTP_201_CREATED, summary="Crear pedido"
)
def create_sales_order(
    body: SalesOrderCreate, db: DbSession, settings: SettingsDep, user: OperatorUser
) -> SalesOrderDetail:
    order_id = service.create_sales_order(db, body, user.email, datetime.now(settings.tz).date())
    return service.get_sales_order(db, order_id)


@sales.get("/orders/{order_id}", response_model=SalesOrderDetail, summary="Detalle de pedido")
def get_sales_order(order_id: int, db: DbSession, _user: CurrentUser) -> SalesOrderDetail:
    return service.get_sales_order(db, order_id)


@sales.patch("/orders/{order_id}/status", response_model=SalesOrderDetail, summary="Despachar o cancelar pedido")
def change_sales_status(order_id: int, body: SalesStatusIn, db: DbSession, user: OperatorUser) -> SalesOrderDetail:
    """PENDING → DISPATCHED (descuenta el producto terminado, 400 si falta stock) o CANCELLED."""
    service.change_sales_status(db, order_id, body.status, user.email)
    return service.get_sales_order(db, order_id)


routers = (erp, purchasing, sales)
