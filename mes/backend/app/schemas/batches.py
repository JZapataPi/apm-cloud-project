from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.schemas.alarms import AlarmOut
from app.schemas.common import Num, NumOpt
from app.schemas.orders import OrderRef
from app.schemas.quality import QualityCheckOut
from app.schemas.recipes import RecipeOut


class BatchOut(BaseModel):
    id: str
    recipe: str | None
    recipe_name: str | None = None
    route: str | None
    status: str | None
    started_at: datetime | None
    ended_at: datetime | None
    target_units: int | None
    units_produced: int | None
    units_packaged: int | None
    progress_pct: float | None = None
    oee: NumOpt = None
    availability: NumOpt = None
    performance: NumOpt = None
    quality: NumOpt = None
    rate_u_min: NumOpt = None
    order_id: int | None = None
    order_code: str | None = None


class OeeSampleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ts: datetime
    batch_id: str | None
    recipe: str | None
    availability: NumOpt = None
    performance: NumOpt = None
    quality: NumOpt = None
    oee: NumOpt = None
    rate_u_min: NumOpt = None


class ConsumptionLine(BaseModel):
    item_id: int
    sku: str
    name: str
    uom: str
    category: str
    qty_per_batch: Num
    theoretical_qty: Num
    current_stock: NumOpt = None
    unit_cost: NumOpt = None


class BatchConsumption(BaseModel):
    factor: Num
    registered: bool
    lines: list[ConsumptionLine]


class BatchDetail(BatchOut):
    recipe_info: RecipeOut | None
    order: OrderRef | None
    oee_samples: list[OeeSampleOut]
    alarms: list[AlarmOut]
    quality_checks: list[QualityCheckOut]
    consumption: BatchConsumption
