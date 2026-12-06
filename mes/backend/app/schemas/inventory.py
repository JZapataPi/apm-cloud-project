from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import Num, NumOpt

Category = Literal["materia_prima", "empaque", "producto_terminado"]
MovementType = Literal["IN", "OUT", "ADJUST"]

_SKU = dict(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")


class ItemCreate(BaseModel):
    sku: str = Field(**_SKU)
    name: str = Field(min_length=1, max_length=200)
    category: Category
    uom: str = Field(min_length=1, max_length=16, description="Unidad de medida (L, kg, und...)")
    current_stock: float = Field(
        default=0, ge=0, allow_inf_nan=False,
        description="Stock inicial; se registra como movimiento de entrada 'Stock inicial'.",
    )
    min_stock: float = Field(default=0, ge=0, allow_inf_nan=False)
    unit_cost: float | None = Field(default=None, ge=0, allow_inf_nan=False, description="COP")


class ItemUpdate(BaseModel):
    """current_stock no es editable aquí: use movimientos de inventario."""

    sku: str | None = Field(default=None, **_SKU)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    category: Category | None = None
    uom: str | None = Field(default=None, min_length=1, max_length=16)
    min_stock: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    unit_cost: float | None = Field(default=None, ge=0, allow_inf_nan=False)


class ItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sku: str
    name: str
    category: str
    uom: str
    current_stock: Num
    min_stock: Num
    unit_cost: NumOpt = None
    low_stock: bool
    stock_value: NumOpt = None


class MovementCreate(BaseModel):
    item_id: int = Field(gt=0)
    type: MovementType
    quantity: float = Field(
        allow_inf_nan=False,
        description="IN/OUT: cantidad positiva. ADJUST: delta con signo (distinto de cero).",
    )
    reason: str | None = Field(default=None, max_length=300)
    ref: str | None = Field(default=None, max_length=100)


class MovementOut(BaseModel):
    id: int
    item_id: int
    sku: str
    item_name: str
    uom: str
    type: str
    quantity: Num
    reason: str | None
    ref: str | None
    created_at: datetime
    created_by: str | None


class MovementResult(MovementOut):
    new_stock: Num


class StockSummary(BaseModel):
    total_items: int
    low_stock_count: int
    total_value: Num
    by_category: dict[str, int]


class StockOut(BaseModel):
    items: list[ItemOut]
    summary: StockSummary


class ConsumeBatchResult(BaseModel):
    batch_id: str
    recipe_code: str
    factor: Num
    movements: list[MovementResult]
