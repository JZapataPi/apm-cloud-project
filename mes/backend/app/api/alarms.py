from typing import Annotated, Literal

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession, Pagination, SettingsDep
from app.models import Alarm
from app.schemas.alarms import AlarmOut
from app.schemas.common import Page
from app.services.timewindows import parse_bound

router = APIRouter(prefix="/api/alarms", tags=["Alarmas"])

_DATE_HELP = "AAAA-MM-DD (día local America/Bogota) o ISO 8601"


@router.get("", response_model=Page[AlarmOut], summary="Listar alarmas (solo lectura)")
def list_alarms(
    db: DbSession,
    page: Pagination,
    settings: SettingsDep,
    _user: CurrentUser,
    severity: Literal["critical", "high", "medium"] | None = None,
    active: Annotated[bool | None, Query(description="true = sin despejar (cleared_at nulo)")] = None,
    acked: Annotated[bool | None, Query(description="true = reconocidas (acked_at no nulo)")] = None,
    code: Annotated[str | None, Query(max_length=64)] = None,
    date_from: Annotated[str | None, Query(alias="from", description=_DATE_HELP)] = None,
    date_to: Annotated[str | None, Query(alias="to", description=_DATE_HELP)] = None,
) -> Page[AlarmOut]:
    """Alarmas activas e históricas del SCADA, más recientes primero.

    Es **solo lectura** a propósito: el SCADA reescribe `acked_at`/`cleared_at` de sus 25
    alarmas más recientes cada ~5 s (nodo *DB historical writer*), así que un reconocimiento
    escrito por el MES se revertiría. Reconozca las alarmas desde el SCADA.
    """
    stmt = select(Alarm)
    if severity:
        stmt = stmt.where(Alarm.severity == severity)
    if active is True:
        stmt = stmt.where(Alarm.cleared_at.is_(None))
    elif active is False:
        stmt = stmt.where(Alarm.cleared_at.is_not(None))
    if acked is True:
        stmt = stmt.where(Alarm.acked_at.is_not(None))
    elif acked is False:
        stmt = stmt.where(Alarm.acked_at.is_(None))
    if code:
        stmt = stmt.where(Alarm.code == code)
    start = parse_bound(date_from, settings.tz, is_end=False)
    end = parse_bound(date_to, settings.tz, is_end=True)
    if start is not None:
        stmt = stmt.where(Alarm.ts >= start)
    if end is not None:
        stmt = stmt.where(Alarm.ts < end)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    alarms = db.scalars(
        stmt.order_by(Alarm.ts.desc().nulls_last(), Alarm.id.desc())
        .offset(page.offset)
        .limit(page.page_size)
    ).all()
    return Page[AlarmOut](
        items=[AlarmOut.model_validate(a) for a in alarms],
        total=total,
        page=page.page,
        page_size=page.page_size,
    )
