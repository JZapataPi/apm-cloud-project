from datetime import datetime

from pydantic import BaseModel

from app.schemas.common import NumOpt


class WindowOut(BaseModel):
    period: str
    label: str
    start: datetime
    end: datetime


class CurrentBatch(BaseModel):
    id: str
    recipe: str | None
    recipe_name: str | None
    route: str | None
    status: str | None
    started_at: datetime | None
    target_units: int | None
    units_produced: int | None
    units_packaged: int | None
    progress_pct: float | None
    oee: NumOpt = None
    availability: NumOpt = None
    performance: NumOpt = None
    quality: NumOpt = None
    rate_u_min: NumOpt = None
    oee_ts: datetime | None = None


class TagValue(BaseModel):
    tag: str
    value: NumOpt = None
    ts: datetime | None = None
    stale: bool


class LineStatus(BaseModel):
    bags_machine: str  # ON | OFF | SIN_DATOS
    cups_machine: str  # ON | OFF | SIN_DATOS
    robot_state: int | None
    robot_state_label: str
    stale: bool
    last_update: datetime | None
    counters: dict[str, float | None]
    tags: list[TagValue]


class KpisOut(BaseModel):
    window: WindowOut
    generated_at: datetime
    units_produced: int
    units_packaged: int
    running_batches: int
    completed_batches: int
    avg_oee: NumOpt = None
    avg_availability: NumOpt = None
    avg_performance: NumOpt = None
    avg_quality: NumOpt = None
    active_alarms: int
    active_alarms_by_severity: dict[str, int]
    current_batches: list[CurrentBatch]
    line_status: LineStatus


class OeePoint(BaseModel):
    bucket: datetime
    availability: NumOpt = None
    performance: NumOpt = None
    quality: NumOpt = None
    oee: NumOpt = None
    rate_u_min: NumOpt = None
    samples: int


class ProductionByRecipe(BaseModel):
    recipe: str | None
    recipe_name: str | None
    units_produced: int
    units_packaged: int
    batches: int


class SeriesOut(BaseModel):
    range: str
    bucket: str
    start: datetime
    end: datetime
    oee: list[OeePoint]
    production_by_recipe: list[ProductionByRecipe]
