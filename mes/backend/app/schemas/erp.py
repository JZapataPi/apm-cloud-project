from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import Num, NumOpt

SupplierKind = Literal["leche", "insumos", "empaques"]
CustomerChannel = Literal["supermercado", "tienda", "institucional", "distribuidor"]
PurchaseStatus = Literal["DRAFT", "SENT", "RECEIVED", "CANCELLED"]
SalesStatus = Literal["PENDING", "DISPATCHED", "CANCELLED"]
MilkResult = Literal["ACEPTADA", "RECHAZADA"]

_Qty = dict(gt=0, allow_inf_nan=False)
_Money = dict(ge=0, allow_inf_nan=False)


# ---- suppliers / customers ---------------------------------------------------


class SupplierIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    tax_id: str | None = Field(default=None, max_length=40)
    kind: SupplierKind
    contact: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    city: str | None = Field(default=None, max_length=80)
    is_active: bool = True


class SupplierOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    tax_id: str | None
    kind: str
    contact: str | None
    phone: str | None
    city: str | None
    is_active: bool


class CustomerIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    tax_id: str | None = Field(default=None, max_length=40)
    channel: CustomerChannel
    city: str | None = Field(default=None, max_length=80)
    contact: str | None = Field(default=None, max_length=120)
    is_active: bool = True


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    tax_id: str | None
    channel: str
    city: str | None
    contact: str | None
    is_active: bool


# ---- document lines ----------------------------------------------------------


class PurchaseLineIn(BaseModel):
    item_id: int = Field(gt=0)
    quantity: float = Field(**_Qty)
    unit_cost: float | None = Field(default=None, **_Money)


class SalesLineIn(BaseModel):
    item_id: int = Field(gt=0)
    quantity: float = Field(**_Qty)
    unit_price: float | None = Field(default=None, **_Money)


class LineOut(BaseModel):
    item_id: int
    sku: str
    item_name: str
    uom: str
    quantity: Num
    unit_value: NumOpt = None
    subtotal: NumOpt = None
    current_stock: Num


# ---- purchase orders ---------------------------------------------------------


class PurchaseOrderCreate(BaseModel):
    supplier_id: int = Field(gt=0)
    expected_date: date | None = None
    notes: str | None = Field(default=None, max_length=2000)
    lines: list[PurchaseLineIn] = Field(min_length=1, max_length=50)


class PurchaseOrderOut(BaseModel):
    id: int
    code: str
    supplier_id: int
    supplier_name: str
    status: str
    expected_date: date | None
    notes: str | None
    created_at: datetime
    received_at: datetime | None
    created_by: str | None
    line_count: int
    total: NumOpt = None


class PurchaseOrderDetail(PurchaseOrderOut):
    lines: list[LineOut]
    allowed_transitions: list[str]


class PurchaseStatusIn(BaseModel):
    status: PurchaseStatus


class PurchaseSuggestionLine(BaseModel):
    item_id: int
    sku: str
    item_name: str
    uom: str
    category: str
    current_stock: Num
    min_stock: Num
    suggested_qty: Num
    unit_cost: NumOpt = None


# ---- milk reception ----------------------------------------------------------


class MilkReceptionCreate(BaseModel):
    supplier_id: int = Field(gt=0)
    liters: float = Field(gt=0, le=50000, allow_inf_nan=False)
    temperature: float = Field(ge=-5, le=60, allow_inf_nan=False, description="°C")
    acidity_th: float = Field(ge=0, le=60, allow_inf_nan=False, description="Grados Thörner (°Th)")
    fat_pct: float | None = Field(default=None, ge=0, le=15, allow_inf_nan=False)
    density: float | None = Field(default=None, ge=1.0, le=1.1, allow_inf_nan=False, description="g/mL")
    antibiotics: bool = Field(description="true = prueba de antibióticos positiva")
    notes: str | None = Field(default=None, max_length=2000)


class MilkReceptionOut(BaseModel):
    id: int
    code: str
    supplier_id: int
    supplier_name: str
    received_at: datetime
    liters: Num
    temperature: Num
    acidity_th: Num
    fat_pct: NumOpt = None
    density: NumOpt = None
    antibiotics: bool
    result: str
    reasons: str | None
    notes: str | None
    created_by: str | None


# ---- sales orders ------------------------------------------------------------


class SalesOrderCreate(BaseModel):
    customer_id: int = Field(gt=0)
    due_date: date | None = None
    notes: str | None = Field(default=None, max_length=2000)
    lines: list[SalesLineIn] = Field(min_length=1, max_length=50)


class SalesOrderOut(BaseModel):
    id: int
    code: str
    customer_id: int
    customer_name: str
    status: str
    due_date: date | None
    notes: str | None
    created_at: datetime
    dispatched_at: datetime | None
    created_by: str | None
    line_count: int
    total: NumOpt = None


class SalesOrderDetail(SalesOrderOut):
    lines: list[LineOut]
    can_dispatch: bool
    missing: list[str]


class SalesStatusIn(BaseModel):
    status: SalesStatus


class ErpSummary(BaseModel):
    open_purchase_orders: int
    pending_sales_orders: int
    milk_liters_7d: Num
    milk_rejected_7d: int
    low_stock_items: int
