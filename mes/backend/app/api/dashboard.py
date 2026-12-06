from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession, SettingsDep
from app.schemas.dashboard import KpisOut, SeriesOut
from app.services import dashboard as service

router = APIRouter(prefix="/api/dashboard", tags=["Panel"])


@router.get("/kpis", response_model=KpisOut, summary="KPIs del día o del turno")
def kpis(
    db: DbSession,
    settings: SettingsDep,
    _user: CurrentUser,
    period: Annotated[
        Literal["day", "shift"],
        Query(description="day = día calendario; shift = turno actual (06-14, 14-22, 22-06)"),
    ] = "day",
) -> KpisOut:
    """KPIs leídos de la BD del SCADA (hora local America/Bogota).

    - Unidades producidas/empacadas: lotes iniciados en la ventana más los lotes en curso.
    - OEE promedio: promedio del último muestreo (acumulado) de cada lote en la ventana.
    - Alarmas activas: `cleared_at IS NULL`.
    - Estado de línea: último valor de cada tag en `tag_history` (stale si > 60 s).
    """
    return service.get_kpis(db, period, settings.tz)


@router.get("/series", response_model=SeriesOut, summary="Series de OEE y producción")
def series(
    db: DbSession,
    _user: CurrentUser,
    range: Annotated[
        Literal["24h", "7d"],
        Query(description="24h = cubetas de 15 min; 7d = cubetas de 1 h"),
    ] = "24h",
) -> SeriesOut:
    """OEE/A/P/Q y tasa (u/min) promediados por cubeta y producción por receta en el rango."""
    return service.get_series(db, range)
