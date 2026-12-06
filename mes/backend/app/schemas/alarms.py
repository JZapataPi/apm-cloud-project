from datetime import datetime

from pydantic import BaseModel, ConfigDict, computed_field


class AlarmOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    ts: datetime | None
    code: str | None
    severity: str | None
    message: str | None
    acked_at: datetime | None
    cleared_at: datetime | None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def active(self) -> bool:
        return self.cleared_at is None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def acked(self) -> bool:
        return self.acked_at is not None
