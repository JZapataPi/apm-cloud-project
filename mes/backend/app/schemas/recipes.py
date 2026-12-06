from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import Num, NumOpt


class RecipeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str | None
    route: str | None
    fill_ml: int | None
    speed_nominal: NumOpt = None
    speed_ref_twin: NumOpt = None
    target_units: int | None
    units_per_box: int | None
    flavor: str | None
    presentation: str | None
    fruit: str | None
    sugar_pct: NumOpt = None


class RecipeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    route: Literal["bags", "cups"] | None = None
    fill_ml: int | None = Field(default=None, gt=0, le=10_000)
    speed_nominal: float | None = Field(default=None, ge=0, le=10_000, allow_inf_nan=False)
    speed_ref_twin: float | None = Field(
        default=None,
        gt=0,
        le=10_000,
        allow_inf_nan=False,
        description="Velocidad calibrada del gemelo usada por el SCADA para el OEE. "
        "Cambiarla exige confirm_speed_ref_twin_change=true.",
    )
    target_units: int | None = Field(default=None, gt=0, le=10_000_000)
    units_per_box: int | None = Field(default=None, gt=0, le=10_000)
    flavor: str | None = Field(default=None, max_length=100)
    presentation: str | None = Field(default=None, max_length=100)
    fruit: str | None = Field(default=None, max_length=100)
    sugar_pct: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    confirm_speed_ref_twin_change: bool = Field(
        default=False,
        description="Debe ser true para modificar speed_ref_twin.",
    )


class BomLine(BaseModel):
    item_id: int
    sku: str
    name: str
    uom: str
    category: str
    qty_per_batch: Num
    unit_cost: NumOpt = None
    line_cost: NumOpt = None


class RecipeStats(BaseModel):
    batch_count: int
    total_produced: int
    total_packaged: int
    avg_final_oee: NumOpt = None
    last_batch_at: datetime | None = None


class RecipeDetail(RecipeOut):
    components: list[BomLine]
    bom_cost: NumOpt = None
    stats: RecipeStats
    scada_notice: str


class RecipeUpdateResult(RecipeDetail):
    message: str
