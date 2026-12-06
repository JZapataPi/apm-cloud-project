from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import NumOpt

QualityResult = Literal["CONFORME", "NO_CONFORME"]


class QualityCheckCreate(BaseModel):
    batch_id: str = Field(min_length=1, max_length=64)
    ph: float | None = Field(default=None, ge=0, le=14, allow_inf_nan=False)
    fat_pct: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    temperature: float | None = Field(
        default=None, ge=-30, le=150, allow_inf_nan=False, description="°C"
    )
    result: QualityResult | None = Field(
        default=None,
        description="Si se omite se sugiere CONFORME/NO_CONFORME según pH 4.4–4.6 y grasa 2.6–3.1 %.",
    )
    notes: str | None = Field(default=None, max_length=2000)
    checked_at: datetime | None = Field(default=None, description="Por defecto, ahora.")


class QualityCheckOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    batch_id: str
    checked_at: datetime
    ph: NumOpt = None
    fat_pct: NumOpt = None
    temperature: NumOpt = None
    result: str | None
    notes: str | None
    checked_by: str | None
