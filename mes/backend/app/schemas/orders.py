from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import NumOpt

OrderStatus = Literal["DRAFT", "RELEASED", "IN_PROGRESS", "COMPLETED", "CANCELLED"]


class OrderCreate(BaseModel):
    code: str | None = Field(
        default=None,
        min_length=3,
        max_length=40,
        pattern=r"^[A-Za-z0-9._-]+$",
        description="Código de la orden. Si se omite se genera OP-AAAAMMDD-NNN.",
    )
    recipe_code: str = Field(min_length=1, max_length=40)
    target_units: int = Field(gt=0, le=10_000_000)
    priority: int = Field(default=0, ge=0, le=100)
    due_date: date | None = None
    notes: str | None = Field(default=None, max_length=2000)


class OrderUpdate(BaseModel):
    recipe_code: str | None = Field(default=None, min_length=1, max_length=40)
    target_units: int | None = Field(default=None, gt=0, le=10_000_000)
    priority: int | None = Field(default=None, ge=0, le=100)
    due_date: date | None = None
    notes: str | None = Field(default=None, max_length=2000)


class OrderStatusUpdate(BaseModel):
    status: OrderStatus


class BatchLinkIn(BaseModel):
    batch_id: str = Field(min_length=1, max_length=64)


class OrderLinkIn(BaseModel):
    order_id: int = Field(gt=0)


class OrderMetrics(BaseModel):
    batch_count: int
    produced: int
    packaged: int
    compliance_pct: float | None
    waste_units: int
    waste_pct: float | None


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    recipe_code: str
    recipe_name: str | None = None
    target_units: int
    priority: int
    status: str
    due_date: date | None
    notes: str | None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    created_by: str | None
    allowed_transitions: list[str]
    metrics: OrderMetrics


class OrderBatchOut(BaseModel):
    id: str
    recipe: str | None
    route: str | None
    status: str | None
    started_at: datetime | None
    ended_at: datetime | None
    target_units: int | None
    units_produced: int | None
    units_packaged: int | None
    oee: NumOpt = None


class OrderDetail(OrderOut):
    batches: list[OrderBatchOut]


class OrderRef(BaseModel):
    id: int
    code: str
    status: str
